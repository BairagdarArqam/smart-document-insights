"""Turn the fictional company's figures into quarterly-report blocks, and the totals behind the annual report.

Every number is calculated here from fin_company_vindhya.yaml, so margins, year-on-year
changes, year-to-date totals and the annual report's totals always agree with each other.
The annual report itself is written in annual_report.py.
Amounts are in ₹ crore.
"""

QUARTER_NAMES = {"Q1": "first", "Q2": "second", "Q3": "third", "Q4": "fourth"}


# --- Calculations ------------------------------------------------------------------


def results(company: dict, quarter: str) -> dict:
    """Work out one quarter's profit and loss from its raw figures."""
    raw = company["quarters"][quarter]
    revenue = round(sum(raw["segments"].values()), 2)
    materials = round(revenue * raw["material_pct"] / 100, 2)
    expenses = materials + raw["employee"] + raw["other_exp"]
    ebitda = round(revenue - expenses, 2)
    pbt = round(ebitda + raw["other_income"] - raw["depreciation"] - raw["finance"], 2)
    tax = round(pbt * company["tax_rate"] / 100, 2)
    pat = round(pbt - tax, 2)
    return {
        "revenue": revenue,
        "other_income": raw["other_income"],
        "materials": materials,
        "employee": raw["employee"],
        "finance": raw["finance"],
        "depreciation": raw["depreciation"],
        "other_exp": raw["other_exp"],
        "ebitda": ebitda,
        "ebitda_margin": round(ebitda / revenue * 100, 1),
        "pbt": pbt,
        "tax": tax,
        "pat": pat,
        "eps": round(pat / company["shares_crore"], 2),
        "segments": raw["segments"],
        "segment_results": segment_results(company, raw["segments"], ebitda - raw["depreciation"]),
    }


def segment_results(company: dict, segments: dict, total: float) -> dict:
    """Split the operating profit across segments by revenue and each segment's margin."""
    weights = {k: v * company["segment_margin_weight"][k] for k, v in segments.items()}
    scale = total / sum(weights.values())
    shares = {k: round(w * scale, 2) for k, w in weights.items()}
    # Put any rounding difference in the last segment so the parts add up exactly.
    last = list(shares)[-1]
    shares[last] = round(total - sum(v for k, v in shares.items() if k != last), 2)
    return shares


def add_up(parts: list[dict]) -> dict:
    """Year-to-date or full-year totals of several quarters."""
    keys = ["revenue", "other_income", "materials", "employee", "finance", "depreciation",
            "other_exp", "ebitda", "pbt", "tax", "pat", "eps"]
    total = {k: round(sum(p[k] for p in parts), 2) for k in keys}
    total["ebitda_margin"] = round(total["ebitda"] / total["revenue"] * 100, 1)
    total["segments"] = {k: round(sum(p["segments"][k] for p in parts), 2) for k in parts[0]["segments"]}
    total["segment_results"] = {
        k: round(sum(p["segment_results"][k] for p in parts), 2) for k in parts[0]["segments"]
    }
    return total


def previous(quarter: str) -> str:
    year, q = int(quarter[2:4]), int(quarter[-1])
    return f"FY{year - 1}Q4" if q == 1 else f"FY{year}Q{q - 1}"


def same_quarter_last_year(quarter: str) -> str:
    return f"FY{int(quarter[2:4]) - 1}{quarter[4:]}"


def year_to_date(company: dict, quarter: str) -> dict:
    year, q = quarter[:4], int(quarter[-1])
    return add_up([results(company, f"{year}Q{i}") for i in range(1, q + 1)])


def money(value: float) -> str:
    return f"{value:,.2f}"


def change(new: float, old: float) -> str:
    pct = (new - old) / old * 100
    return f"{'up' if pct >= 0 else 'down'} {abs(pct):.1f}%"


# --- Quarterly results ---------------------------------------------------------------


def quarterly_blocks(company: dict, sheet: dict) -> list[dict]:
    quarter = sheet["quarter"]
    now = results(company, quarter)
    prev = results(company, previous(quarter))
    last_year = results(company, same_quarter_last_year(quarter))
    ytd = year_to_date(company, quarter)
    ytd_last = year_to_date(company, same_quarter_last_year(quarter))
    end = company["quarters"][quarter]["end"]
    q_word = QUARTER_NAMES[quarter[-2:]]
    is_year_end = quarter.endswith("Q4")
    kind = "Audited" if is_year_end else "Unaudited"
    period = f"Quarter and Year Ended {end}" if is_year_end else f"Quarter Ended {end}"

    pl_rows = [
        ("Revenue from operations", "revenue"),
        ("Other income", "other_income"),
        ("Cost of materials consumed", "materials"),
        ("Employee benefits expense", "employee"),
        ("Finance costs", "finance"),
        ("Depreciation and amortisation expense", "depreciation"),
        ("Other expenses", "other_exp"),
        ("Profit before tax", "pbt"),
        ("Tax expense", "tax"),
        ("Net profit for the period", "pat"),
        ("Earnings per share, basic (₹)", "eps"),
    ]
    columns = [now, prev, last_year, ytd, ytd_last]
    pl_table = {
        "header": ["Particulars", f"Quarter ended {end}", f"Quarter ended {company['quarters'][previous(quarter)]['end']}",
                   f"Quarter ended {company['quarters'][same_quarter_last_year(quarter)]['end']}",
                   "Year to date (this year)", "Year to date (last year)"],
        "widths": [34, 14, 14, 14, 12, 12],
        "rows": [[label] + [money(c[key]) for c in columns] for label, key in pl_rows],
    }
    seg_names = company["segments"]
    seg_table = {
        "header": ["Segment", f"Revenue, quarter ended {end}", "Revenue, same quarter last year",
                   f"Result, quarter ended {end}", "Result, same quarter last year"],
        "widths": [30, 17, 17, 17, 17],
        "rows": [
            [seg_names[k], money(now["segments"][k]), money(last_year["segments"][k]),
             money(now["segment_results"][k]), money(last_year["segment_results"][k])]
            for k in seg_names
        ],
    }
    highlights = (
        f"Revenue from operations for the {q_word} quarter was ₹{money(now['revenue'])} crore, "
        f"{change(now['revenue'], last_year['revenue'])} from ₹{money(last_year['revenue'])} crore in the "
        f"same quarter last year. EBITDA was ₹{money(now['ebitda'])} crore, a margin of {now['ebitda_margin']}%, "
        f"compared with {last_year['ebitda_margin']}% a year ago. Net profit for the quarter was "
        f"₹{money(now['pat'])} crore and basic earnings per share were ₹{money(now['eps'])}."
    )
    ytd_line = (
        f"For the year to date, revenue from operations was ₹{money(ytd['revenue'])} crore "
        f"({change(ytd['revenue'], ytd_last['revenue'])}) and net profit was ₹{money(ytd['pat'])} crore."
    )
    notes = [
        f"1. The above results were reviewed by the Audit Committee and approved by the Board of "
        f"Directors at its meeting held on {sheet['board_date']}. The statutory auditors have carried out "
        f"{'an audit' if is_year_end else 'a limited review'} of these results.",
        "2. The results have been prepared in accordance with the Indian Accounting Standards (Ind AS) "
        "notified under Section 133 of the Companies Act, 2013.",
        "3. The Company reports three segments under Ind AS 108, Operating Segments: Edible Oils, "
        "Packaged Flour, and Spices and Ready Mixes. Segment result is profit before interest, other income "
        "and tax.",
    ] + [f"{i}. {text}" for i, text in enumerate(sheet.get("notes", []), start=4)]

    return [
        {"title": company["name"].upper()},
        {"paragraphs": [f"CIN: {company['cin']}. Registered office: {company['office']}. Website: {company['website']}."]},
        {"heading": f"Statement of {kind} Financial Results for the {period}",
         "paragraphs": ["(₹ in crore, except per share data)"], "table": pl_table},
        {"heading": "Segment-wise Revenue and Results", "paragraphs": ["(₹ in crore)"], "table": seg_table},
        {"heading": "Highlights", "paragraphs": [highlights, ytd_line]},
        {"heading": "Management Commentary", "paragraphs": sheet["commentary"]},
        {"heading": "Notes", "paragraphs": notes},
        {"paragraphs": [f"For and on behalf of the Board of Directors, {company['managing_director']}, "
                        f"Managing Director (DIN {company['md_din']}). Place: Indore. Date: {sheet['board_date']}."]},
    ]


# --- Helpers for the annual report (eval/annual_report.py) ---------------------------------


MONTHS = ["April", "May", "June", "July", "August", "September", "October", "November",
          "December", "January", "February", "March"]


def split(total: float, weights: list[float], digits: int = 2) -> list[float]:
    """Split `total` in proportion to `weights` so the rounded parts add up exactly."""
    scale = total / sum(weights)
    parts = [round(w * scale, digits) for w in weights]
    parts[-1] = round(total - sum(parts[:-1]), digits)
    return parts


def indian(number: float, digits: int = 0) -> str:
    """Format with Indian digit grouping, e.g. 2,45,310."""
    text = f"{abs(number):.{digits}f}"
    whole, _, fraction = text.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join(([head] if head else []) + groups) + "," + tail
    sign = "-" if number < 0 else ""
    return sign + whole + (f".{fraction}" if fraction else "")


def table_block(heading: str | None, rows: list[list], header: list[str], widths=None, paragraphs=None) -> dict:
    block = {"table": {"header": header, "rows": rows}}
    if widths:
        block["table"]["widths"] = widths
    if heading:
        block["heading"] = heading
    if paragraphs:
        block["paragraphs"] = paragraphs
    return block
