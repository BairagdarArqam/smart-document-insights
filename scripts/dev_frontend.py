"""Run the app for frontend work, with a stub LLM instead of Groq.

The real app, real embedding model and real Chroma + SQLite, but every LLM call goes to
StubLLM below, so working on the page never uses the Groq quota and needs no API key.
Data goes to a fresh temporary folder, so each run starts with an empty library.

    python scripts/dev_frontend.py              # http://127.0.0.1:8001
    python scripts/dev_frontend.py --fail       # every LLM call fails (503): error states
    python scripts/dev_frontend.py --delay 5    # slow LLM: see the loading states

In Ask, a question containing "unverified" gets a reply with no citations (Unverified
badge), and one containing "notfound" gets NOT_FOUND. In Reports, the last heading sent
always gets NOT_FOUND, so the "not covered" state shows up too. In Compare, every part
sent becomes one difference that cites its A and B labels.

The stub builds its replies from the text of the prompt it receives, copying quotes
word for word from the sources, so the server's quote and citation checks accept them
just as they would a real reply. Nothing here is used by the app or the tests.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

NUMBER = re.compile(r"(?:₹|Rs\.?|INR|\$)\s?[\d,]+(?:\.\d+)?|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
                    r"|\d+(?:\.\d+)?\s?%|\d+\s(?:days|months|years)")
RISKY = re.compile(r"\b(shall|must|penalty|terminat\w*|liable|default|loss|risk|limitation)\b", re.I)
LEVELS = ["High", "Medium", "Low"]


def words_around(text: str, start: int, count: int = 12) -> str:
    """About `count` words copied exactly from text, starting near position start."""
    first = max(0, len(text[:start].split()) - 3)
    chosen = []
    for word in text.split()[first:first + count]:
        if "|" in word:  # table rows are checked cell by cell; stop at a cell border
            break
        chosen.append(word)
    return " ".join(chosen)


def split_sources(text: str) -> dict[str, str]:
    """{"S1": text, ...} from "[S1] ..." blocks, each starting a line."""
    pieces = re.split(r"(?m)^\[(S\d+)\][ ]?(?:\(p\. \d+\) )?", text)
    return {pieces[i]: pieces[i + 1].strip() for i in range(1, len(pieces) - 1, 2)}


def pick_kind(kinds: list[str], value: str) -> str:
    wanted = "date" if re.search(r"\d[/-]\d", value) else "amount"
    return next((k for k in kinds if wanted in k), kinds[0] if kinds else "fact")


class StubLLM:
    model = "dev-stub"

    def __init__(self, fail: bool, delay: float) -> None:
        self.fail = fail
        self.delay = delay

    def complete(self, system: str, user: str, json_mode: bool = False) -> str:
        from app.errors import LLMUnavailableError

        time.sleep(self.delay)
        if self.fail:
            raise LLMUnavailableError("The answer service is busy right now. Please try again in a minute.")
        if system.startswith("You sort documents"):
            return self.detect(user)
        if "list what matters in it" in system:
            return self.map(system, user)
        if system.startswith("You write the overview"):
            return self.reduce(user)
        if system.startswith("You answer questions"):
            return self.answer(user)
        if system.startswith("You write a report"):
            return self.report(user)
        if system.startswith("You compare two documents"):
            return self.compare(user)
        return "{}"

    def detect(self, user: str) -> str:
        name = user.splitlines()[0].lower()
        rules = [("legal", ("agreement", "nda", "licence", "contract", "deed", "divorce", "rent")),
                 ("financial", ("report", "quarter", "q1", "q2", "loan", "sanction")),
                 ("research", ("paper", "arxiv", "review", "study")),
                 ("business", ("plan", "minutes", "proposal", "market", "vendor"))]
        section = next((key for key, words in rules if any(w in name for w in words)), "general")
        return json.dumps({"section": section})

    def map(self, system: str, user: str) -> str:
        found = re.search(r'"kind" is one of: (.+?)\.\s', system, re.S)
        kinds = [k.strip() for k in found.group(1).split(",")] if found else []
        acts = re.findall(r"^\s+- (\w+): (.+?) \(", system, re.M)
        facts, warnings, laws = [], [], []
        for label, text in split_sources(user).items():
            for match in list(NUMBER.finditer(text))[:2]:
                facts.append({"kind": pick_kind(kinds, match.group()), "value": match.group(),
                              "source": label, "quote": words_around(text, match.start())})
            risky = RISKY.search(text)
            if risky and len(warnings) < 3:
                warnings.append({
                    "title": f"Clause with “{risky.group().lower()}”",
                    "explanation": "Placeholder warning from the dev stub; no AI was called.",
                    "level": LEVELS[len(warnings) % 3], "source": label,
                    "quote": words_around(text, risky.start())})
            for act_id, name in acts:
                short = name.split(",")[0].lower()
                at = text.lower().find(short)
                if at >= 0:
                    laws.append({"id": act_id, "source": label, "quote": words_around(text, at)})
        return json.dumps({"facts": facts[:15], "warnings": warnings, "laws": laws})

    def reduce(self, user: str) -> str:
        blocks, _, warning_text = user.partition("\n\nWarnings:\n")
        sources = split_sources(blocks)
        first = next(iter(sources.values()), "")
        sections = {}
        for number, body in re.findall(r"(?m)^Section (\d+): [^\n]*\n(.*?)(?=^Section \d+:|\Z)", blocks, re.S):
            text = next(iter(split_sources(body).values()), "")
            sections[number] = f"Stub summary: {' '.join(text.split()[:20])}…"
        warnings = {}
        for number, rest in re.findall(r"(?m)^W(\d+) \(\w+\): (.*)$", warning_text):
            title, _, explanation = rest.partition(". ")
            warnings[f"W{number}"] = {"title": title, "explanation": explanation}
        return json.dumps({
            "key_takeaway": f"Dev stub, no AI was called. The top section begins: {' '.join(first.split()[:30])}…",
            "evidence": [{"source": "S1", "quote": words_around(first, 0)}],
            "sections": sections, "warnings": warnings})

    def answer(self, user: str) -> str:
        question = user.rpartition("Question:")[2].lower()
        if "notfound" in question:
            return "NOT_FOUND"
        if "unverified" in question:
            return "This reply cites nothing, so the server marks it unverified."
        sources = split_sources(user.partition("Question:")[0])
        texts = list(sources.values())
        # The answer prompt puts "file, page" on the label's line; skip that line.
        first = texts[0].partition("\n")[2] if texts else ""
        reply = (f"Dev stub, no AI was called. The best-matching passage starts: "
                 f"“{' '.join(first.split()[:25])}…” [S1].")
        if len(texts) > 1:
            reply += " The next closest passage is here [S2]."
        return reply


    def report(self, user: str) -> str:
        source_text, _, heading_text = user.partition("\n\nHeadings:\n")
        # Each source's first line is "file, page"; the text starts on the next line.
        texts = {label: text.partition("\n")[2] for label, text in split_sources(source_text).items()}
        headings = re.findall(r"(?m)^(\d+)\. .*\(most relevant sources: ([^)]*)\)$", heading_text)
        parts = {}
        for index, (number, suggested) in enumerate(headings):
            if index == len(headings) - 1 and len(headings) > 1:
                parts[number] = "NOT_FOUND"
                continue
            label = suggested.split(",")[0].strip()
            words = " ".join(texts.get(label, "").split()[:20])
            parts[number] = f"Dev stub, no AI was called. The closest passage says: “{words}…” [{label}]."
        return json.dumps({"parts": parts})

    def compare(self, user: str) -> str:
        differences = []
        for number, block in re.findall(r"(?m)^Part (\d+) \([^)]*\):\n(.*?)(?=^Part \d+ |\Z)", user, re.S):
            sides = []
            for label, text in re.findall(r"(?m)^\[([AB]\d+)\] \([^)]*\)\n(.*?)(?=^\[[AB]\d+\] |\Z)", block, re.S):
                document = "A" if label.startswith("A") else "B"
                sides.append(f"{document} says “{' '.join(text.split()[:12])}…” [{label}]")
            differences.append({"title": f"Part {number} differs (dev stub)",
                                "detail": "Dev stub, no AI was called. " + "; ".join(sides) + "."})
        return json.dumps({"differences": differences})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--fail", action="store_true", help="every LLM call fails with 503")
    parser.add_argument("--delay", type=float, default=1.0, help="seconds per LLM call")
    args = parser.parse_args()

    # Set before app.config is imported, so the app writes to the temporary folder.
    data = Path(tempfile.mkdtemp(prefix="sdi-dev-"))
    os.environ["CHROMA_DIR"] = str(data / "chroma")
    os.environ["SQLITE_PATH"] = str(data / "data.sqlite")
    print(f"Dev data folder: {data}")

    import uvicorn

    from app.main import app, get_llm, get_map_llm

    stub = StubLLM(fail=args.fail, delay=args.delay)
    app.dependency_overrides[get_llm] = lambda: stub
    app.dependency_overrides[get_map_llm] = lambda: stub
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
