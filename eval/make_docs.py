"""Build the evaluation documents in eval/docs/ from the fact sheets in eval/factsheets/.

    python eval/make_docs.py           build every document, eval/docs/manifest.json
                                       and eval/questions.jsonl
    python eval/make_docs.py --check   rebuild in a temp folder and compare with both

Every document is fictional. After building a file we read it back with our own
extract.py, find each fact from the fact sheet, and record the pages it is on. So the
answer pages in the manifest are measured, never guessed. The build stops with an error
if a fact cannot be found, if a clause marked `cross_page_break` did not cross a page or
has blank space above it, or
if a document breaks one of its own rules (e.g. the annual report's planted fact page).

Runs give byte-identical files: fixed dates, fixed random seeds and committed fonts.
The one exception is the password-protected PDF, whose encryption always adds random
bytes; for that file we compare the decrypted text instead.
"""

import argparse
import hashlib
import io
import json
import random
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import docx
import pymupdf
import yaml
from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFilter

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent))  # so `app` imports when run as a script

from app.errors import UnreadableFileError  # noqa: E402
from app.services.extract import extract_pages  # noqa: E402
from eval import annual_report, financials  # noqa: E402
from eval.readback import FOOTER, find_pages, normalise, page_texts  # noqa: E402

FACTSHEETS = EVAL_DIR / "factsheets"
DOCS = EVAL_DIR / "docs"
QUESTIONS = EVAL_DIR / "questions.jsonl"
MANUAL_QUESTIONS = EVAL_DIR / "manual_questions.yaml"
FONTS = EVAL_DIR / "fonts"

# A fixed date in every file, so a rebuild gives the same bytes.
FIXED_DATE = datetime(2026, 1, 1, tzinfo=timezone.utc)

LINE_HEIGHT = 5.6  # mm, for 10.5 pt body text
MARGIN = 20  # mm
KEEP_WITH_HEADING = 30  # mm of space a heading needs below it


# --- Building PDFs ---------------------------------------------------------------


class TestPDF(FPDF):
    """An A4 PDF with our fonts and a footer on every page marking it as fictional."""

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Sans", "", 8)
        self.cell(0, 6, f"{FOOTER} · Page {self.page_no()} of {{nb}}", align="C")


def new_pdf(language: str, title: str, footer: bool = True) -> FPDF:
    pdf = TestPDF(format="A4") if footer else FPDF(format="A4")
    pdf.set_margins(MARGIN, MARGIN, MARGIN)
    pdf.set_auto_page_break(True, margin=MARGIN)
    pdf.add_font("Sans", "", FONTS / "NotoSans-Regular.ttf")
    pdf.add_font("Sans", "B", FONTS / "NotoSans-Bold.ttf")
    pdf.add_font("Deva", "", FONTS / "NotoSansDevanagari-Regular.ttf")
    pdf.add_font("Deva", "B", FONTS / "NotoSansDevanagari-Bold.ttf")
    # Text shaping joins Devanagari letters into the right conjuncts and vowel signs.
    pdf.set_text_shaping(True)
    main, other = ("Deva", "Sans") if language in ("hi", "mr") else ("Sans", "Deva")
    pdf.set_font(main, "", 10.5)
    # Characters missing from the main font (e.g. ₹ or English words) come from the other.
    pdf.set_fallback_fonts([other])
    pdf.set_creation_date(FIXED_DATE)
    pdf.set_title(title)
    pdf.set_author("Smart Document Insights test set")
    pdf.set_subject(FOOTER)
    pdf.add_page()
    return pdf


PARAGRAPH_GAP = 1.8  # mm after each paragraph
HEADING_BEFORE, HEADING_LINE, HEADING_AFTER = 1.5, 6.5, 0.8  # mm


def lines_of(pdf: FPDF, text: str, align: str) -> int:
    """How many lines `text` takes in the current font, measured without drawing it."""
    return len(pdf.multi_cell(0, LINE_HEIGHT, text.strip(), align=align, dry_run=True, output="LINES"))


def y_after_paragraph(pdf: FPDF, lines: int) -> float:
    """Where the next text would start after a paragraph of `lines` lines, which may
    run over onto the next page."""
    y = pdf.get_y()
    fits = int((pdf.page_break_trigger - y) / LINE_HEIGHT + 1e-6)
    if lines <= fits:
        return y + lines * LINE_HEIGHT + PARAGRAPH_GAP
    per_page = int((pdf.page_break_trigger - pdf.t_margin) / LINE_HEIGHT + 1e-6)
    return pdf.t_margin + ((lines - fits) % per_page) * LINE_HEIGHT + PARAGRAPH_GAP


def block_height(pdf: FPDF, block: dict, align: str) -> float:
    family = pdf.font_family
    height = 0.0
    if "heading" in block:
        pdf.set_font(family, "B", 11.5)
        lines = len(pdf.multi_cell(0, HEADING_LINE, block["heading"], dry_run=True, output="LINES"))
        pdf.set_font(family, "", 10.5)
        height += HEADING_BEFORE + lines * HEADING_LINE + HEADING_AFTER
    for text in block.get("paragraphs", []):
        height += lines_of(pdf, text, align) * LINE_HEIGHT + PARAGRAPH_GAP
    return height


def write_lead_in(pdf: FPDF, block: dict, align: str) -> None:
    """Write just enough of the block's `lead_in` sentences that the block starts near the
    foot of a page and runs onto the next one.

    This is how a clause is made to cross a page break on purpose without leaving blank
    space above it: the page is filled with ordinary text instead. The lead-in sentences
    are written as the end of the section before, so they read naturally.
    """
    sentences = block.get("lead_in", [])
    # The block must start with room for its heading and two lines of text, as a real
    # page would break, and must leave at least two lines for the next page.
    heading = block_height(pdf, {"heading": block["heading"]}, align) if "heading" in block else 0
    room_needed = heading + 2 * LINE_HEIGHT
    room_allowed = block_height(pdf, block, align) - 2 * LINE_HEIGHT
    for count in range(len(sentences) + 1):
        text = " ".join(sentences[:count])
        y = y_after_paragraph(pdf, lines_of(pdf, text, align)) if count else pdf.get_y()
        if room_needed <= pdf.page_break_trigger - y <= room_allowed:
            if count:
                write_paragraph(pdf, text, align)
            return
    raise ValueError(f"Not enough lead_in sentences to make this block cross a page: "
                     f"{block.get('heading') or block.get('paragraphs', ['?'])[0][:40]}")


def write_paragraph(pdf: FPDF, text: str, align: str) -> None:
    pdf.multi_cell(0, LINE_HEIGHT, text.strip(), align=align, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(PARAGRAPH_GAP)


def render_blocks(pdf: FPDF, blocks: list[dict], language: str) -> None:
    """Lay out the fact sheet's blocks in order."""
    family = pdf.font_family
    # Justified text looks like a real contract; Devanagari reads better left-aligned.
    align = "L" if language in ("hi", "mr") else "J"
    for block in blocks:
        if block.get("page_break"):
            pdf.add_page()
        if block.get("cross_page_break"):
            write_lead_in(pdf, block, align)
        elif "heading" in block and pdf.will_page_break(KEEP_WITH_HEADING):
            # Don't leave a heading alone at the foot of a page, as a real report wouldn't.
            pdf.add_page()
        if "title" in block:
            pdf.set_font(family, "B", 15)
            pdf.multi_cell(0, 8, block["title"], align="C", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)
            pdf.set_font(family, "", 10.5)
        if "heading" in block:
            pdf.ln(HEADING_BEFORE)
            pdf.set_font(family, "B", 11.5)
            pdf.multi_cell(0, HEADING_LINE, block["heading"], new_x="LMARGIN", new_y="NEXT")
            pdf.set_font(family, "", 10.5)
            pdf.ln(HEADING_AFTER)
        if block.get("columns") == 2:
            with pdf.text_columns(ncols=2, gutter=7, text_align=align, balance=True, line_height=1.3) as columns:
                for text in block.get("paragraphs", []):
                    columns.write(text.strip() + "\n\n")
        else:
            for text in block.get("paragraphs", []):
                write_paragraph(pdf, text, align)
        if "table" in block:
            render_table(pdf, block["table"])
        if "signatures" in block:
            for line in block["signatures"]:
                pdf.ln(8)
                pdf.multi_cell(0, LINE_HEIGHT, "______________________________", new_x="LMARGIN", new_y="NEXT")
                pdf.multi_cell(0, LINE_HEIGHT, line, new_x="LMARGIN", new_y="NEXT")


def check_table(table: dict) -> None:
    """Every row must have as many cells as the header.

    Otherwise values sit under the wrong column in the PDF and the test document says
    something the fact sheet doesn't. An unquoted comma in a YAML header such as
    [Food, packaging and commission] silently makes two columns, so this check exists.
    """
    columns = len(table["header"])
    for row in table["rows"]:
        if len(row) != columns:
            raise ValueError(f"Table row has {len(row)} cells but the header has {columns}: "
                             f"header {table['header']}, row {row}")


def render_table(pdf: FPDF, table: dict) -> None:
    check_table(table)
    pdf.set_font(pdf.font_family, "", 9.5)
    widths = table.get("widths")
    with pdf.table(col_widths=widths, line_height=5.2, text_align="LEFT") as out:
        header = out.row()
        for cell in table["header"]:
            header.cell(str(cell))
        for row in table["rows"]:
            cells = out.row()
            for cell in row:
                cells.cell(str(cell))
    pdf.set_font(pdf.font_family, "", 10.5)
    pdf.ln(3)


def pdf_bytes(pdf: FPDF) -> bytes:
    return map_leftover_glyphs(pdf, bytes(pdf.output()))


def map_leftover_glyphs(pdf: FPDF, data: bytes) -> bytes:
    """Give every glyph a Unicode mapping, so the text reads back correctly.

    Some Devanagari syllables are drawn with two glyphs, e.g. "दि" is the vowel sign
    "ि" drawn first, then "द". fpdf2 maps the whole syllable to the first glyph and
    leaves the second glyph with no mapping, so PDF readers print its raw code (a stray
    "&" or "0") inside the word. We map those leftover glyphs to a zero-width space,
    which our extractor removes. An empty mapping would be cleaner, but PyMuPDF ignores it.
    """
    leftovers = {
        font.name: [code for glyph, code in font.subset.items() if glyph is not None and glyph.unicode == ()]
        for font in pdf.fonts.values()
    }
    leftovers = {name: codes for name, codes in leftovers.items() if codes}
    if not leftovers:
        return data
    document = pymupdf.open(stream=data, filetype="pdf")
    for xref in range(1, document.xref_length()):
        if document.xref_get_key(xref, "Subtype") != ("name", "/Type0"):
            continue
        name = document.xref_get_key(xref, "BaseFont")[1].split("+")[-1]
        kind, to_unicode = document.xref_get_key(xref, "ToUnicode")
        if name not in leftovers or kind != "xref":
            continue
        stream_xref = int(to_unicode.split()[0])
        cmap = document.xref_stream(stream_xref).decode("latin-1")
        extra = "".join(f"<{code:04X}> <200B>\n" for code in leftovers[name])
        cmap = cmap.replace("endcmap", f"{len(leftovers[name])} beginbfchar\n{extra}endbfchar\nendcmap", 1)
        document.update_stream(stream_xref, cmap.encode("latin-1"))
    return document.tobytes(garbage=3, deflate=True, no_new_id=True)


def build_pdf(sheet: dict) -> bytes:
    pdf = new_pdf(sheet["language"], sheet["id"])
    render_blocks(pdf, sheet["blocks"], sheet["language"])
    return pdf_bytes(pdf)


# --- Other formats and edge cases -------------------------------------------------


def build_docx(sheet: dict) -> bytes:
    document = docx.Document()
    document.core_properties.created = FIXED_DATE.replace(tzinfo=None)
    document.core_properties.modified = FIXED_DATE.replace(tzinfo=None)
    document.sections[0].footer.paragraphs[0].text = FOOTER
    for block in sheet["blocks"]:
        if block.get("page_break"):
            document.add_page_break()
        if "title" in block:
            document.add_heading(block["title"], level=1)
        if "heading" in block:
            document.add_heading(block["heading"], level=2)
        for text in block.get("paragraphs", []):
            document.add_paragraph(text.strip())
    buffer = io.BytesIO()
    document.save(buffer)
    return with_fixed_zip_dates(buffer.getvalue())


def with_fixed_zip_dates(data: bytes) -> bytes:
    """A .docx is a zip file, and zip entries carry the time they were written.
    Repack it with one fixed time so every run gives the same bytes."""
    source = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            fixed = zipfile.ZipInfo(item.filename, date_time=FIXED_DATE.timetuple()[:6])
            fixed.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(fixed, source.read(item.filename))
    return out.getvalue()


def build_txt(sheet: dict) -> bytes:
    pages = [[f"({FOOTER})"]]
    for block in sheet["blocks"]:
        if block.get("page_break"):
            pages.append([])
        for key in ("title", "heading"):
            if key in block:
                pages[-1].append(block[key])
        pages[-1].extend(text.strip() for text in block.get("paragraphs", []))
    # A form feed (\f) marks a page break in a text file.
    return "\f".join("\n\n".join(page) for page in pages).encode("utf-8")


def build_scanned(sheet: dict) -> bytes:
    """A page that is only an image, like a phone scan. No text layer at all."""
    original = pymupdf.open(stream=build_pdf(sheet), filetype="pdf")
    pixmap = original[0].get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    image = Image.open(io.BytesIO(pixmap.tobytes("png"))).convert("L")

    # Make it look scanned: slightly tilted, slightly blurred, a few specks of dirt.
    # A fixed seed gives the same specks every run.
    image = image.rotate(0.7, resample=Image.BICUBIC, expand=False, fillcolor=255)
    rng = random.Random(sheet["seed"])
    draw = ImageDraw.Draw(image)
    for _ in range(1500):
        x, y = rng.randrange(image.width), rng.randrange(image.height)
        draw.point((x, y), fill=rng.randrange(90, 200))
    image = image.filter(ImageFilter.GaussianBlur(0.6))

    png = io.BytesIO()
    image.save(png, format="PNG", optimize=False)
    pdf = FPDF(format="A4")  # no footer: any text at all would stop it being a scan
    pdf.set_creation_date(FIXED_DATE)
    pdf.add_page()
    pdf.image(io.BytesIO(png.getvalue()), x=0, y=0, w=210, h=297)
    return pdf_bytes(pdf)


def build_encrypted(sheet: dict) -> bytes:
    """A normal PDF, then locked with AES-256 by PyMuPDF (fpdf2's AES needs an extra package)."""
    document = pymupdf.open(stream=build_pdf(sheet), filetype="pdf")
    return document.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw=sheet["owner_password"],
        user_pw=sheet["user_password"],
        garbage=3,
        deflate=True,
    )


def build_blank(sheet: dict) -> bytes:
    pdf = FPDF(format="A4")  # no footer: the pages must be truly empty
    pdf.set_creation_date(FIXED_DATE)
    for _ in range(sheet["pages"]):
        pdf.add_page()
    return pdf_bytes(pdf)


BUILDERS = {
    "pdf": build_pdf,
    "docx": build_docx,
    "txt": build_txt,
    "scanned": build_scanned,
    "encrypted": build_encrypted,
    "blank": build_blank,
}


def build(sheet: dict, sheets: dict[str, dict]) -> bytes:
    kind = sheet.get("kind", "pdf")
    if kind == "quarterly":
        sheet = {**sheet, "blocks": financials.quarterly_blocks(sheets[sheet["company"]], sheet)}
        kind = "pdf"
    elif kind == "annual":
        sheet = {**sheet, "blocks": annual_report.annual_blocks(sheets[sheet["company"]], sheet)}
        kind = "pdf"
    return BUILDERS[kind](sheet)


# --- Reading back and checking ------------------------------------------------------


def check(sheet: dict, data: bytes) -> dict:
    """Read the built file back and return its manifest entry. Raise if anything is wrong."""
    name = sheet["filename"]
    entry: dict = {"file": name, "section": sheet["section"], "language": sheet["language"]}

    if sheet.get("expect") == "unreadable":
        try:
            extract_pages(data, name)
        except UnreadableFileError:
            entry["expect"] = "unreadable"
            return entry
        raise AssertionError(f"{name}: expected to be unreadable without the password")

    pages = page_texts(data, name)
    entry["pages"] = len(pages)

    if sheet.get("expect") == "no_text":
        if any(text for _, text in pages):
            raise AssertionError(f"{name}: expected no text layer at all")
        entry["expect"] = "no_text"
        return entry

    if sheet["language"] in ("hi", "mr"):
        # Proof that Devanagari is shaped and mapped correctly: every piece of text we
        # wrote must come back out of the PDF exactly, letter for letter.
        full_text = normalise(" ".join(text for _, text in pages))
        for block in sheet.get("blocks", []):
            pieces = [block[k] for k in ("title", "heading") if k in block] + block.get("paragraphs", [])
            for piece in pieces:
                if normalise(piece) not in full_text:
                    raise AssertionError(f"{name}: Devanagari text did not read back exactly: {piece[:50]}")

    facts = {}
    for key, phrase in sheet.get("facts", {}).items():
        found = find_pages(str(phrase), pages)
        if found is None:
            raise AssertionError(f"{name}: fact '{key}' not found in the text read back")
        facts[key] = {"text": str(phrase), "page_start": found[0], "page_end": found[1]}
    entry["facts"] = facts

    for block in sheet.get("blocks", []):
        if block.get("cross_page_break"):
            clause = " ".join(block.get("paragraphs", []))
            found = find_pages(clause, pages)
            if found is None or found[0] == found[1]:
                raise AssertionError(f"{name}: clause did not cross a page break: {clause[:50]}")
            if largest_gap(data, found[0]) > MAX_GAP:
                raise AssertionError(f"{name}: blank space on page {found[0]} before a clause: {clause[:50]}")
            entry.setdefault("cross_page_clauses", []).append(
                {"starts": clause[:60], "page_start": found[0], "page_end": found[1]}
            )

    for key, (low, high) in sheet.get("fact_page_must_be", {}).items():
        if not low <= facts[key]["page_start"] <= high:
            raise AssertionError(f"{name}: fact '{key}' is on page {facts[key]['page_start']}, wanted {low}-{high}")
    if "min_pages" in sheet and entry["pages"] < sheet["min_pages"]:
        raise AssertionError(f"{name}: only {entry['pages']} pages, wanted {sheet['min_pages']}+")
    return entry


MAX_GAP = 12  # mm: more empty space than this between two pieces of text looks like a hole


def largest_gap(data: bytes, page_number: int) -> float:
    """The largest empty vertical space, in mm, between two text blocks on a page,
    leaving out the footer."""
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        page = pdf[page_number - 1]
        footer_top = page.rect.height - 15 * 72 / 25.4
        boxes = sorted(b[:4] for b in page.get_text("blocks") if b[1] < footer_top)
    gaps = [boxes[i + 1][1] - max(b[3] for b in boxes[: i + 1]) for i in range(len(boxes) - 1)]
    return max(gaps, default=0) * 25.4 / 72


def decrypted_text(data: bytes, password: str) -> str:
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        pdf.authenticate(password)
        return "".join(page.get_text() for page in pdf)


# --- Main --------------------------------------------------------------------------


def load_sheets() -> dict[str, dict]:
    sheets = {}
    for path in sorted(FACTSHEETS.glob("*.yaml")):
        sheet = yaml.safe_load(path.read_text(encoding="utf-8"))
        sheets[sheet["id"]] = sheet
    # A sheet can reuse another sheet's content, e.g. the TXT copy of the DOCX notice.
    for sheet in sheets.values():
        if "content_from" in sheet:
            sheet["blocks"] = sheets[sheet["content_from"]]["blocks"]
    return sheets


def build_all(out_dir: Path) -> dict:
    sheets = load_sheets()
    manifest = {}
    for sheet in sheets.values():
        if "filename" not in sheet:
            continue  # a data-only sheet, e.g. the company figures
        data = build(sheet, sheets)
        entry = check(sheet, data)
        target = out_dir / sheet["filename"]
        if sheet.get("kind") == "encrypted" and target.exists():
            # Keep the existing file if only the random encryption bytes would change.
            old = target.read_bytes()
            if decrypted_text(old, sheet["user_password"]) == decrypted_text(data, sheet["user_password"]):
                data = old
        target.write_bytes(data)
        entry["sha256"] = hashlib.sha256(data).hexdigest()
        manifest[sheet["id"]] = entry
        print(f"  {sheet['filename']:48} {entry.get('pages', '-'):>4} pages")
    return manifest


# --- Questions ---------------------------------------------------------------------------


def question_row(qid: str, doc: str, section: str, language: str, question: dict,
                 evidence: list[str] | None, pages: list[tuple[int, int]], source: str) -> dict:
    """One line of questions.jsonl. A question the document can't answer has no pages.

    `language` is the document's language; `question_language` is the language the
    question is asked in. They differ for cross-language questions (e.g. an English
    question about a Marathi agreement), which a fact-sheet question marks with
    `language: en`.
    """
    answerable = question["answer"] is not None
    return {
        "id": qid,
        "doc": doc,
        "section": section,
        "language": language,
        "question_language": question.get("language", language),
        "question": question["question"],
        "answer": question["answer"],
        "evidence": evidence if answerable else None,
        "page_start": min(start for start, _ in pages) if answerable else None,
        "page_end": max(end for _, end in pages) if answerable else None,
        "source": source,
    }


def generated_questions(manifest: dict, sheets: dict) -> list[dict]:
    """Questions from the fact sheets. Their pages come from the facts in the manifest."""
    rows = []
    for sheet_id, entry in sorted(manifest.items()):
        sheet = sheets[sheet_id]
        for number, question in enumerate(sheet.get("questions", []), start=1):
            evidence = [str(sheet["facts"][key]) for key in question["facts"]]
            if entry.get("expect") == "no_text":
                # A scan: no text to measure yet. It is one page, so the answer is on p. 1.
                pages = [(1, entry["pages"])]
            else:
                pages = [(entry["facts"][k]["page_start"], entry["facts"][k]["page_end"]) for k in question["facts"]]
            if question["answer"] is not None and not pages:
                raise AssertionError(f"{sheet_id}: question {number} has an answer but no facts")
            row = question_row(f"{sheet_id}#{number}", entry["file"], entry["section"], entry["language"],
                               question, evidence, pages, "generated")
            if entry.get("expect") == "no_text":
                row["needs_ocr"] = True
            rows.append(row)
    return rows


def manual_questions() -> list[dict]:
    """Hand-written questions for the real documents. Pages are found in the files."""
    rows = []
    for document in yaml.safe_load(MANUAL_QUESTIONS.read_text(encoding="utf-8"))["documents"]:
        path = DOCS / document["file"]
        if not path.exists():
            sys.exit(f"{document['file']} is missing: run python eval/fetch_docs.py first")
        pages = page_texts(path.read_bytes(), document["file"])
        for number, question in enumerate(document["questions"], start=1):
            evidence = question.get("evidence") or []
            found = []
            for text in evidence:
                where = find_pages(text, pages)
                if where is None:
                    raise AssertionError(f"{document['file']}: evidence not found: {text}")
                found.append(where)
            rows.append(question_row(f"{Path(document['file']).stem}#{number}", document["file"],
                                     document["section"], document["language"], question,
                                     evidence, found, "manual"))
    return rows


def questions_jsonl(manifest: dict) -> str:
    rows = generated_questions(manifest, load_sheets()) + manual_questions()
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="rebuild in a temp folder and compare")
    args = parser.parse_args()

    if not args.check:
        DOCS.mkdir(exist_ok=True)
        manifest = build_all(DOCS)
        (DOCS / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        QUESTIONS.write_text(questions_jsonl(manifest), encoding="utf-8")
        print(f"Built {len(manifest)} documents into {DOCS}, and {QUESTIONS.name}")
        return

    committed = json.loads((DOCS / "manifest.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as temp:
        # Start from the committed encrypted file so it can be kept as it is.
        for entry in committed.values():
            if entry.get("expect") == "unreadable":
                (Path(temp) / entry["file"]).write_bytes((DOCS / entry["file"]).read_bytes())
        fresh = build_all(Path(temp))
    if fresh != committed:
        changed = [k for k in fresh.keys() | committed.keys() if fresh.get(k) != committed.get(k)]
        sys.exit(f"Rebuild differs from eval/docs for: {', '.join(sorted(changed))}")
    if questions_jsonl(fresh) != QUESTIONS.read_text(encoding="utf-8"):
        sys.exit(f"{QUESTIONS.name} is out of date: run python eval/make_docs.py")
    print("Rebuild matches eval/docs and questions.jsonl exactly.")


if __name__ == "__main__":
    main()
