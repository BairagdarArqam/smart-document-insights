"""Turn the fictional company's figures into quarterly-report and annual-report blocks.

Every number is calculated here from fin_company_vindhya.yaml, so margins, year-on-year
changes, year-to-date totals and the annual report's totals always agree with each other.
Amounts are in ₹ crore.
"""

import random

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


# --- Annual report ---------------------------------------------------------------------

STATES = ["Madhya Pradesh", "Maharashtra", "Rajasthan", "Chhattisgarh", "Other states"]
SHUTDOWN_REASONS = [
    ("Planned", "Annual maintenance of boiler and pressure vessels"),
    ("Planned", "Statutory inspection of boiler by the Inspector of Boilers"),
    ("Planned", "Replacement of packing machine sealing jaws"),
    ("Unplanned", "Grid power failure from the electricity board"),
    ("Unplanned", "Breakdown of expeller main shaft bearing"),
    ("Unplanned", "Shortage of raw material after heavy rain"),
    ("Planned", "Cleaning and calibration of filling lines"),
    ("Unplanned", "Leak in steam line to the deodoriser"),
]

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


def year_figures(company: dict, sheet: dict) -> dict:
    """FY25 from the quarters, FY24 from its own line items in the sheet."""
    fy25 = add_up([results(company, f"FY25Q{i}") for i in range(1, 5)])
    fy25["eps"] = round(fy25["pat"] / company["shares_crore"], 2)
    raw = sheet["fy24"]
    ebitda = round(raw["revenue"] - raw["materials"] - raw["employee"] - raw["other_exp"], 2)
    pbt = round(ebitda + raw["other_income"] - raw["depreciation"] - raw["finance"], 2)
    tax = round(pbt * company["tax_rate"] / 100, 2)
    fy24 = {**raw, "ebitda": ebitda, "pbt": pbt, "tax": tax, "pat": round(pbt - tax, 2)}
    fy24["eps"] = round(fy24["pat"] / company["shares_crore"], 2)
    return {"fy25": fy25, "fy24": fy24}


def annual_blocks(company: dict, sheet: dict) -> list[dict]:
    years = year_figures(company, sheet)
    fy25, fy24 = years["fy25"], years["fy24"]
    blocks: list[dict] = []
    blocks += cover_and_letter(company, sheet)
    blocks += corporate_information(company, sheet)
    blocks += highlights(company, sheet, fy25, fy24)
    blocks += ten_year_record(sheet, fy25)
    blocks += board_report(company, sheet, fy25)
    blocks += board_annexures(sheet)
    blocks += board_policies()
    blocks += management_discussion(company, sheet, fy25)
    blocks += market_review(company, sheet)
    blocks += depot_reviews()
    for plant in sheet["plants"]:
        blocks += plant_review(plant)
    blocks += governance(company, sheet)
    statements, notes = financial_statements(company, sheet, fy25, fy24)
    blocks += statements + notes
    blocks += csr_report(sheet, fy24)
    blocks += sustainability(sheet)
    blocks += value_chain(sheet)
    blocks += principles_report()
    blocks += shareholder_reference(sheet)
    blocks += glossary()
    blocks += agm_notice(company, sheet)
    return blocks


def cover_and_letter(company: dict, sheet: dict) -> list[dict]:
    return [
        {"title": company["name"].upper()},
        {"title": f"{sheet['report_number']} Annual Report {sheet['year']}"},
        {"paragraphs": [
            f"CIN: {company['cin']}. Registered office: {company['office']}. Website: {company['website']}.",
            "Contents: Chairman's letter; Financial highlights; Board's report; Management discussion "
            "and analysis; Plant reviews; Report on corporate governance; Financial statements; Notes to "
            "the financial statements; Report on CSR activities; Business responsibility and "
            "sustainability report; Notice of the Annual General Meeting.",
        ]},
        {"page_break": True, "heading": "Chairman's Letter", "paragraphs": sheet["chairman_letter"]
         + [f"{sheet['chairman']}, Chairman"]},
    ]


def highlights(company: dict, sheet: dict, fy25: dict, fy24: dict) -> list[dict]:
    history = dict(sheet["history"])
    history["FY24"] = {**history["FY24"], "ebitda": fy24["ebitda"], "pat": fy24["pat"]}
    net_worth_fy25 = round(history["FY24"]["net_worth"] + fy25["pat"] - sheet["fy24_dividend_paid"], 2)
    history["FY25"] = {"revenue": fy25["revenue"], "ebitda": fy25["ebitda"], "pat": fy25["pat"],
                       "net_worth": net_worth_fy25}
    rows = []
    for label, key in [("Revenue from operations", "revenue"), ("EBITDA", "ebitda"),
                       ("Net profit", "pat"), ("Net worth", "net_worth")]:
        rows.append([label] + [money(history[y][key]) for y in ["FY21", "FY22", "FY23", "FY24", "FY25"]])
    rows.append(["EBITDA margin (%)"] + [
        f"{history[y]['ebitda'] / history[y]['revenue'] * 100:.1f}" for y in ["FY21", "FY22", "FY23", "FY24", "FY25"]
    ])
    quarter_rows = []
    for i in range(1, 5):
        r = results(company, f"FY25Q{i}")
        quarter_rows.append([f"Q{i} (ended {company['quarters'][f'FY25Q{i}']['end']})", money(r["revenue"]),
                             money(r["ebitda"]), f"{r['ebitda_margin']}", money(r["pat"]), money(r["eps"])])
    names = company["segments"]
    seg_rows = [[names[k], money(fy25["segments"][k]), f"{fy25['segments'][k] / fy25['revenue'] * 100:.1f}",
                 money(fy25["segment_results"][k])] for k in names]
    summary = (
        f"Revenue from operations for FY {sheet['year']} was ₹{money(fy25['revenue'])} crore, "
        f"{change(fy25['revenue'], fy24['revenue'])} over the previous year. EBITDA was "
        f"₹{money(fy25['ebitda'])} crore and net profit was ₹{money(fy25['pat'])} crore. Basic earnings per "
        f"share were ₹{money(fy25['eps'])}."
    )
    return [
        table_block("Financial Highlights: Five Years at a Glance", rows,
                    ["₹ crore", "FY21", "FY22", "FY23", "FY24", "FY25"], [40, 16, 16, 16, 16, 16], [summary]),
        table_block("Segment Revenue and Results, FY 2024-25", seg_rows,
                    ["Segment", "Revenue (₹ crore)", "Share of revenue (%)", "Segment result (₹ crore)"]),
        table_block("Quarterly Results, FY 2024-25 (₹ crore)", quarter_rows,
                    ["Quarter", "Revenue", "EBITDA", "EBITDA margin (%)", "Net profit", "EPS (₹)"]),
    ]


def board_report(company: dict, sheet: dict, fy25: dict) -> list[dict]:
    rows = [[label, money(fy25[key])] for label, key in [
        ("Revenue from operations", "revenue"), ("Other income", "other_income"),
        ("Profit before depreciation, finance costs and tax", "ebitda"), ("Finance costs", "finance"),
        ("Depreciation and amortisation", "depreciation"), ("Profit before tax", "pbt"),
        ("Tax expense", "tax"), ("Net profit for the year", "pat")]]
    return [
        {"page_break": True, "heading": "Board's Report", "paragraphs": [
            "Dear Members, your Directors are pleased to present the "
            f"{sheet['report_number']} Annual Report of the Company together with the audited financial "
            f"statements for the year ended 31 March 2025."]},
        table_block("Financial Results", rows, ["Particulars", "FY 2024-25 (₹ crore)"], [120, 50]),
        {"paragraphs": sheet["board_report"]},
    ]


def management_discussion(company: dict, sheet: dict, fy25: dict) -> list[dict]:
    names = company["segments"]
    segment_text = [
        f"{names[k]}. Revenue was ₹{money(fy25['segments'][k])} crore and the segment result was "
        f"₹{money(fy25['segment_results'][k])} crore, a margin of "
        f"{fy25['segment_results'][k] / fy25['segments'][k] * 100:.1f}%."
        for k in names
    ]
    return [
        {"page_break": True, "heading": "Management Discussion and Analysis", "paragraphs": sheet["industry"]},
        {"heading": "Opportunities and Threats", "paragraphs": sheet["opportunities"]},
        {"heading": "Segment Performance", "paragraphs": segment_text},
        {"heading": "Human Resources", "paragraphs": [
            "The Company had 3,412 permanent employees at the end of the year, of whom 14% were women. "
            "Employee turnover fell from 11.2% to 9.6%. The skill development centre at Dewas trained 640 "
            "operators and technicians during the year, including 180 young people from nearby villages."]},
        {"heading": "Information Technology", "paragraphs": [
            "A new distributor management system went live in July 2024. Distributors now place 81% of their "
            "orders through the mobile application, which has cut the average order-to-dispatch time from "
            "41 hours to 26 hours."]},
        {"heading": "Internal Control Systems", "paragraphs": [
            "The Company has internal control systems suited to its size and the nature of its business. An "
            "independent firm carries out internal audits of all plants and depots under a plan approved by "
            "the Audit Committee, which reviews the findings and the actions taken every quarter."]},
        {"heading": "Outlook", "paragraphs": [
            "We expect demand for branded staples to keep growing in our markets. For FY 2025-26 our priorities "
            "are to fill the new Dewas flour line, to grow ready-to-cook mixes, and to begin work on a spices "
            "plant in Maharashtra."]},
        table_block("Key Risks and How We Manage Them", [list(r) for r in sheet["risks"]],
                    ["Risk", "What could happen", "How we manage it"], [36, 67, 67]),
    ]


def plant_review(plant: dict) -> list[dict]:
    """Two to three pages per plant: monthly production, quality, people and safety."""
    rng = random.Random(plant["seed"])
    utilisation = rng.uniform(0.62, 0.88)
    annual = plant["capacity_tpd"] * 330 * utilisation
    season = [rng.uniform(0.85, 1.15) for _ in MONTHS]
    monthly = split(annual, season, 0)
    share_a = rng.uniform(0.55, 0.75)
    power_base, water_base = rng.uniform(38, 95), rng.uniform(0.6, 2.4)

    rows = []
    for month, total in zip(MONTHS, monthly):
        a = round(total * share_a)
        util = total / (plant["capacity_tpd"] * 27.5) * 100
        rows.append([month, indian(a), indian(total - a), indian(total), f"{util:.1f}",
                     f"{power_base * rng.uniform(0.94, 1.06):.1f}", f"{water_base * rng.uniform(0.9, 1.1):.2f}"])
    total_a = sum(round(t * share_a) for t in monthly)
    rows.append(["Total", indian(total_a), indian(annual - total_a), indian(round(annual)),
                 f"{utilisation * 100:.1f}", "", ""])

    quality = []
    for month in MONTHS:
        tested = rng.randint(180, 420)
        rejected = rng.randint(0, 6)
        quality.append([month, tested, rejected, f"{rejected / tested * 100:.2f}", rng.randint(0, 9)])

    headcount = int(plant["capacity_tpd"] * rng.uniform(0.35, 0.6)) + 40
    contract = int(headcount * rng.uniform(0.4, 0.9))
    hours = (headcount + contract) * 2496
    ltifr = rng.uniform(0.0, 0.9)
    training = headcount * rng.randint(14, 32)
    product_a, product_b = plant["products"]
    summary = (
        f"The plant at {plant['location']} has an installed capacity of {plant['capacity_tpd']} tonnes per day "
        f"and has been in operation since {plant['since']}. It produced {indian(round(annual))} tonnes "
        f"during the year at an average capacity utilisation of {utilisation * 100:.1f}%."
    )
    people = (
        f"People and safety. At the year end the plant had {headcount} employees and {contract} contract "
        f"workers. They worked {indian(hours)} man-hours with a lost-time injury frequency rate of "
        f"{ltifr:.2f} per million man-hours, and received {indian(training)} hours of training."
    )
    dispatch_rows = []
    for month, total in zip(MONTHS, monthly):
        parts = split(total, [rng.uniform(0.2, 1.0) for _ in STATES], 0)
        dispatch_rows.append([month] + [indian(x) for x in parts] + [indian(total)])
    environment_rows = []
    for month, total in zip(MONTHS, monthly):
        power = total * power_base * rng.uniform(0.95, 1.05) / 1000
        water = total * water_base * rng.uniform(0.92, 1.08)
        environment_rows.append([month, f"{power:,.1f}", indian(total * rng.uniform(0.08, 0.22)),
                                 indian(water), indian(water * rng.uniform(0.55, 0.85))])
    shutdowns = []
    for _ in range(rng.randint(4, 6)):
        month = rng.choice(MONTHS)
        kind, reason = rng.choice(SHUTDOWN_REASONS)
        shutdowns.append([f"{rng.randint(1, 28)} {month}", kind, reason, rng.choice([4, 6, 8, 12, 16, 24, 36, 48])])
    shutdowns.sort(key=lambda row: (MONTHS.index(row[0].split()[1]), int(row[0].split()[0])))
    best = max(range(12), key=lambda i: monthly[i])
    worst = min(range(12), key=lambda i: monthly[i])
    stop_hours = sum(row[3] for row in shutdowns)
    unplanned = sum(row[3] for row in shutdowns if row[1] == "Unplanned")
    rejection_first = sum(r[2] for r in quality[:6]) / sum(r[1] for r in quality[:6]) * 100
    rejection_second = sum(r[2] for r in quality[6:]) / sum(r[1] for r in quality[6:]) * 100
    last_year = annual * rng.uniform(0.9, 1.04)
    review = [
        f"Production. Output was {indian(round(annual))} tonnes against {indian(round(last_year))} tonnes in the "
        f"previous year, {change(annual, last_year)}. The busiest month was {MONTHS[best]}, with "
        f"{indian(monthly[best])} tonnes, and the quietest was {MONTHS[worst]}, with {indian(monthly[worst])} tonnes. "
        f"{product_a} made up {share_a * 100:.0f}% of output.",
        f"Reliability. The plant was stopped for {stop_hours} hours during the year, of which {unplanned} hours "
        f"were unplanned. The longest single stoppage was {max(row[3] for row in shutdowns)} hours. All planned "
        "shutdowns were completed within their scheduled time.",
        f"Quality. The batch rejection rate was {rejection_first:.2f}% in the first half of the year and "
        f"{rejection_second:.2f}% in the second half. Every rejected batch was reprocessed or destroyed under "
        "supervision, and none reached the market.",
    ]
    product = product_a.lower()
    if "oil" in product or "vanaspati" in product:
        parameter_names = ["Free fatty acid (%)", "Moisture (%)", "Colour (Lovibond red units)"]
        ranges = [(0.05, 0.25), (0.02, 0.1), (1.2, 3.5)]
    elif "atta" in product or "sooji" in product or "besan" in product:
        parameter_names = ["Moisture (%)", "Gluten (%)", "Total ash (%)"]
        ranges = [(10.5, 13.5), (8.5, 11.5), (1.1, 1.8)]
    else:
        parameter_names = ["Moisture (%)", "Volatile oil (ml per 100 g)", "Microbial count (thousand cfu/g)"]
        ranges = [(7.5, 10.5), (1.5, 3.8), (5, 60)]
    parameters = [[month] + [f"{rng.uniform(low, high):.2f}" for low, high in ranges] for month in MONTHS]
    maintenance = []
    for month in MONTHS:
        parts = [rng.uniform(1.5, 9) * plant["capacity_tpd"] / 300 for _ in range(4)]
        maintenance.append([month] + [f"{x:.2f}" for x in parts] + [f"{sum(parts):.2f}"])
    sources = [("Farmer producer organisations", 0.9), ("Mandi purchases", 1.2), ("Farmer partnership programme", 0.8),
               ("Imports", 0.6 if "oil" in product_a.lower() else 0.05), ("Other suppliers", 0.4)]
    receipts = []
    for month, total in zip(MONTHS, monthly):
        parts = split(total * rng.uniform(1.03, 1.12), [w * rng.uniform(0.7, 1.3) for _, w in sources], 0)
        receipts.append([month] + [indian(x) for x in parts])
    targets = [
        ["Capacity utilisation (%)", f"{utilisation * 100 + rng.uniform(1, 6):.1f}", f"{utilisation * 100:.1f}"],
        ["Batch rejection rate (%)", "0.80", f"{(rejection_first + rejection_second) / 2:.2f}"],
        ["Power per tonne (kWh)", f"{power_base * 0.97:.1f}", f"{power_base:.1f}"],
        ["Water per tonne (kL)", f"{water_base * 0.95:.2f}", f"{water_base:.2f}"],
        ["Lost-time injury frequency rate", "0.00", f"{ltifr:.2f}"],
        ["Unplanned stoppage (hours)", "24", str(unplanned)],
        ["Training hours per employee", "20", f"{training / headcount:.1f}"],
    ]
    return [
        {"page_break": True, "heading": f"Plant Review: {plant['name']}", "paragraphs": [summary, plant["narrative"]] + review},
        table_block("Raw Material Receipts by Source (tonnes)", receipts, ["Month"] + [name for name, _ in sources]),
        table_block("Key Results Against Target", targets, ["Measure", "Target", "Actual"], [90, 40, 40]),
        table_block("Maintenance Spend (₹ lakh)", maintenance,
                    ["Month", "Mechanical", "Electrical", "Spares consumed", "Contract labour", "Total"]),
        table_block("Monthly Production", rows,
                    ["Month", f"{product_a} (t)", f"{product_b} (t)", "Total (t)", "Utilisation (%)",
                     "Power (kWh/t)", "Water (kL/t)"], [24, 26, 26, 22, 24, 24, 24]),
        table_block("Dispatches by State (tonnes)", dispatch_rows, ["Month"] + STATES + ["Total"]),
        table_block("Quality", quality,
                    ["Month", "Batches tested", "Batches rejected", "Rejection rate (%)", "Consumer complaints"]),
        table_block("Product Quality Parameters (monthly average)", parameters, ["Month"] + parameter_names),
        table_block("Energy and Environment", environment_rows,
                    ["Month", "Power (MWh)", "Steam (t)", "Water drawn (kL)", "Effluent treated (kL)"]),
        table_block("Planned and Unplanned Shutdowns", shutdowns,
                    ["Date", "Type", "Reason", "Duration (hours)"], [26, 26, 94, 24]),
        {"paragraphs": [people]},
    ]


FIRST_NAMES = ["Amit", "Sanjay", "Priya", "Rohit", "Deepa", "Manoj", "Swati", "Arvind", "Kiran", "Nitin",
               "Pallavi", "Suresh", "Rekha", "Vivek", "Anjali", "Prakash", "Sneha", "Gaurav", "Shweta", "Harish"]
LAST_NAMES = ["Sharma", "Patidar", "Joshi", "Verma", "Dubey", "Tiwari", "Agrawal", "Pawar", "Choudhary", "Saxena",
              "Kulkarni", "Thakur", "Mishra", "Bhargava", "Solanki", "Rathi", "Nagar", "Pandey", "Gupta", "Yadav"]
DISTRICTS = {
    "Madhya Pradesh": ["Indore", "Dewas", "Ujjain", "Ratlam", "Bhopal", "Sagar", "Jabalpur", "Gwalior", "Rewa", "Satna"],
    "Maharashtra": ["Nagpur", "Akola", "Amravati", "Jalgaon", "Nashik", "Aurangabad"],
    "Rajasthan": ["Kota", "Jhalawar", "Bundi", "Bhilwara", "Ajmer"],
    "Chhattisgarh": ["Raipur", "Bilaspur", "Durg", "Rajnandgaon"],
    "Gujarat": ["Vadodara", "Godhra"],
    "Uttar Pradesh": ["Jhansi", "Lalitpur"],
    "Telangana": ["Adilabad"],
}
TRADE_WORDS = ["Traders", "Enterprises", "Agencies", "Distributors", "Sales Corporation", "Marketing", "& Sons"]
VILLAGE_PARTS = ["Kheda", "Pura", "Khedi", "Gaon", "Wadi", "Nagar", "Pipalya", "Barodiya", "Sonkatch", "Jamuniya"]


def person(rng: random.Random) -> str:
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def board_annexures(sheet: dict) -> list[dict]:
    """Annexures to the Board's report: energy, top employees, secretarial audit, related parties."""
    rng = random.Random(31)
    measures = [
        "replaced old motors with IE3 high-efficiency motors", "installed variable frequency drives on cooling tower fans",
        "recovered condensate from the refinery for boiler feed water", "switched yard lighting to LED fittings",
        "insulated steam lines and repaired 140 steam traps", "installed a rooftop solar plant",
        "optimised compressed air pressure from 7.5 to 6.5 bar", "moved the boiler from coal to briquettes made from crop residue",
    ]
    energy_rows = []
    for plant in sheet["plants"]:
        energy_rows.append([plant["name"], rng.choice(measures), indian(rng.randint(80, 900)), f"{rng.uniform(2, 45):.2f}"])
    designations = ["Vice President, Procurement", "General Manager, Sales", "Plant Head, Indore", "Plant Head, Butibori",
                    "General Manager, Quality", "Head, Human Resources", "Head, Information Technology",
                    "General Manager, Exports", "Plant Head, Kota", "Head, Supply Chain"]
    employees = []
    for designation in designations:
        employees.append([person(rng), designation, f"{rng.uniform(42, 138):.2f}", rng.randint(31, 58),
                          rng.randint(2004, 2023)])
    employees.sort(key=lambda row: -float(row[2]))
    return [
        {"page_break": True, "heading": "Annexure A to the Board's Report: Conservation of Energy",
         "paragraphs": ["The steps taken at each plant to save energy during the year, the annual saving in "
                        "electricity and the capital spent, are given below."]},
        table_block(None, energy_rows, ["Plant", "Measure taken", "Saving (MWh per year)", "Cost (₹ lakh)"],
                    [24, 96, 26, 24]),
        {"heading": "Annexure B to the Board's Report: Particulars of Employees",
         "paragraphs": ["The ten employees with the highest remuneration during the year are listed below. "
                        "None of them is a relative of any Director."]},
        table_block(None, employees, ["Name", "Designation", "Remuneration (₹ lakh)", "Age", "Joined in"],
                    [36, 66, 26, 16, 26]),
        {"heading": "Annexure C to the Board's Report: Secretarial Audit Report", "paragraphs": [
            f"To the Members of the Company. We, {sheet['secretarial_auditor']}, have conducted the secretarial "
            "audit of the compliance with applicable statutory provisions and the adherence to good corporate "
            "practices by the Company for the financial year ended 31 March 2025.",
            "We have examined the books, papers, minute books, forms and returns filed and other records "
            "maintained by the Company under the Companies Act, 2013 and the rules made under it, the "
            "Securities Contracts (Regulation) Act, 1956, the Depositories Act, 1996, and the regulations of "
            "the Securities and Exchange Board of India that apply to the Company.",
            "We have also examined compliance with the laws specifically applicable to the Company, namely the "
            "Food Safety and Standards Act, 2006, the Legal Metrology Act, 2009 and the Essential Commodities "
            "Act, 1955, to the extent of the records shown to us.",
            "During the period under review, the Company has complied with the provisions of the Acts, rules, "
            "regulations and standards mentioned above. The Board is duly constituted with a proper balance "
            "of executive, non-executive and independent Directors.",
            "Adequate notice was given to all Directors for the Board meetings, and agenda and detailed notes "
            "on the agenda were sent at least seven days in advance. Decisions were carried through by "
            "majority, and no Director recorded a dissent."]},
        {"heading": "Annexure D to the Board's Report: Contracts with Related Parties",
         "paragraphs": ["Details of material contracts or arrangements entered into at arm's length basis:"]},
        table_block(None, [["Jain Agro Holdings Private Limited", "Promoter group company", "Lease of the head office building at Indore",
                            "Five years from 1 April 2022", "₹1.20 crore per year", "11 February 2022"]],
                    ["Related party", "Relationship", "Nature of contract", "Duration", "Value", "Board approval"],
                    [34, 28, 36, 26, 22, 24]),
    ]


def market_review(company: dict, sheet: dict) -> list[dict]:
    """Monthly sales by state and the product portfolio."""
    rng = random.Random(41)
    states = ["Madhya Pradesh", "Maharashtra", "Rajasthan", "Chhattisgarh", "Gujarat", "Uttar Pradesh", "Telangana"]
    weights = [46, 19, 11, 10, 6, 5, 3]
    rows = []
    for quarter in range(1, 5):
        revenue = results(company, f"FY25Q{quarter}")["revenue"]
        for month_revenue, month in zip(split(revenue, [rng.uniform(0.9, 1.1) for _ in range(3)]),
                                        MONTHS[(quarter - 1) * 3: quarter * 3]):
            parts = split(month_revenue, [w * rng.uniform(0.9, 1.1) for w in weights])
            rows.append([month] + [money(x) for x in parts] + [money(month_revenue)])
    products = []
    catalogue = [
        ("Vindhya Gold", "Refined soybean oil", ["1 L pouch", "5 L jar", "15 kg tin"]),
        ("Vindhya Gold", "Kachi ghani mustard oil", ["500 ml bottle", "1 L bottle", "5 L jar"]),
        ("Vindhya Gold", "Groundnut oil", ["1 L pouch", "5 L jar"]),
        ("Vindhya Gold", "Cotton seed oil", ["1 L pouch", "15 kg tin"]),
        ("Vindhya", "Vanaspati", ["1 kg pack", "15 kg tin"]),
        ("Annapurna Chakki", "Whole wheat atta", ["1 kg", "5 kg", "10 kg"]),
        ("Annapurna Chakki", "Multigrain atta", ["1 kg", "5 kg"]),
        ("Annapurna", "Sooji", ["500 g", "1 kg"]),
        ("Annapurna", "Maida", ["500 g", "1 kg"]),
        ("Annapurna", "Besan", ["500 g", "1 kg"]),
        ("Malwa Masala", "Turmeric powder", ["100 g", "200 g", "500 g"]),
        ("Malwa Masala", "Chilli powder", ["100 g", "200 g", "500 g"]),
        ("Malwa Masala", "Garam masala", ["50 g", "100 g"]),
        ("Malwa Masala", "Kitchen king masala", ["50 g", "100 g"]),
        ("Malwa Masala", "Poha mix", ["200 g"]),
        ("Malwa Masala", "Upma mix", ["200 g"]),
    ]
    for brand, product, packs in catalogue:
        for pack in packs:
            products.append([brand, product, pack, f"{rng.uniform(25, 2600):.0f}", rng.randint(2006, 2024)])
    return [
        table_block("Monthly Revenue by State, FY 2024-25 (₹ crore)", rows, ["Month"] + states + ["Total"]),
        {"heading": "Product Portfolio", "paragraphs": [
            f"The Company sells {len(products)} stock-keeping units under three brands. Maximum retail prices "
            "below are as on 31 March 2025."]},
        table_block(None, products, ["Brand", "Product", "Pack size", "MRP (₹)", "Launched in"], [34, 52, 32, 24, 28]),
    ]


def value_chain(sheet: dict) -> list[dict]:
    """Our distributor network and the villages in the farmer partnership programme."""
    rng = random.Random(53)
    distributors = []
    for state, districts in DISTRICTS.items():
        for district in districts:
            for _ in range(rng.randint(5, 9)):
                name = f"{rng.choice(LAST_NAMES)} {rng.choice(TRADE_WORDS)}"
                distributors.append([name, district, state, rng.randint(2005, 2024),
                                     rng.choice(["All", "Oils", "Oils and flour", "Spices", "Flour and spices"])])
    villages = []
    for district in ["Dewas", "Ujjain", "Sagar", "Kota", "Akola", "Raisen", "Ratlam", "Jabalpur"]:
        for _ in range(rng.randint(18, 24)):
            village = f"{rng.choice(['Bhim', 'Ram', 'Sita', 'Gopal', 'Hari', 'Shiv', 'Laxmi', 'Kishan'])}{rng.choice(VILLAGE_PARTS).lower()}"
            farmers = rng.randint(40, 190)
            villages.append([village, district, farmers, indian(farmers * rng.uniform(2.1, 4.8)),
                             rng.choice(["Soybean", "Mustard", "Soybean and wheat", "Mustard and wheat", "Cotton"])])
    payment_districts = ["Dewas", "Ujjain", "Sagar", "Kota", "Akola", "Raisen", "Ratlam", "Jabalpur"]
    payments = [[month] + [f"{rng.uniform(1.5, 14):.2f}" for _ in payment_districts] for month in MONTHS]
    base = [4850, 5720, 2410, 6380, 12400, 15800]
    prices = [[month] + [indian(b * rng.uniform(0.93, 1.09)) for b in base] for month in MONTHS]
    by_state = []
    for state, districts in DISTRICTS.items():
        by_state.append([state, sum(1 for row in distributors if row[2] == state), len(districts)])
    by_state.append(["Total", len(distributors), sum(len(d) for d in DISTRICTS.values())])
    directory = [[p["name"], p["location"], " and ".join(p["products"]), p["capacity_tpd"]] for p in sheet["plants"]]
    return [
        {"page_break": True, "heading": "Our Distribution Network", "paragraphs": [
            f"The Company sells through {len(distributors)} distributors who serve about 1.6 lakh retail "
            "outlets. The list below shows each distributor, the district it serves and the product lines it carries."]},
        table_block(None, distributors, ["Distributor", "District", "State", "Since", "Product lines"], [46, 30, 34, 18, 42]),
        {"heading": "Farmer Partnership Programme", "paragraphs": [
            "Under the programme, farmers receive certified seed at cost, free soil testing, crop advice by "
            "SMS in Hindi and Marathi, and an assured purchase price announced before sowing. The villages "
            "covered are listed below."]},
        table_block(None, villages, ["Village", "District", "Farmers enrolled", "Area (acres)", "Main crops"],
                    [36, 28, 28, 28, 50]),
        table_block("Payments to Partner Farmers by District (₹ crore)", payments, ["Month"] + payment_districts),
        table_block("Average Price Paid to Partner Farmers (₹ per quintal)", prices,
                    ["Month", "Soybean", "Mustard", "Wheat", "Groundnut", "Turmeric", "Chilli"],
                    paragraphs=["The assured price announced before sowing is a floor. When the market price is "
                                "higher, farmers are paid the market price on the day of delivery."]),
        table_block("Distributors by State", by_state, ["State", "Distributors", "Districts covered"], [80, 45, 45]),
        table_block("Plant Directory", directory, ["Plant", "Address", "Main products", "Capacity (t/day)"],
                    [22, 70, 56, 22]),
    ]


DEPOTS = ["Bhopal", "Gwalior", "Rewa", "Satna", "Khandwa", "Chhindwara", "Nagpur", "Amravati", "Jalgaon",
          "Nashik", "Kota", "Ajmer", "Bhilwara", "Raipur", "Bilaspur", "Vadodara", "Jhansi", "Hoshangabad"]


def board_policies() -> list[dict]:
    return [
        {"page_break": True, "heading": "Annexure E to the Board's Report: Dividend Distribution Policy", "paragraphs": [
            "Purpose. This policy sets out how the Board decides the dividend to recommend to shareholders, so "
            "that shareholders know what to expect and the Company keeps enough money for its growth.",
            "Factors the Board considers. The Board looks at the profit for the year, the cash generated by "
            "operations, the capital expenditure planned for the next two years, the level of borrowings, and "
            "any restrictions in loan agreements. It also considers the dividend paid in earlier years, so that "
            "dividends are steady.",
            "Target payout. In normal years the Board aims to pay between 12% and 20% of the profit for the "
            "year as dividend. The Board may pay less in a year of large investment, and will record its reasons.",
            "When no dividend may be paid. The Board will not recommend a dividend if the Company has made a loss "
            "for the year and has no free reserves, or if a lender has a right to block the payment.",
            "Review. The policy is reviewed by the Board every three years, or earlier if the law changes."]},
        {"heading": "Annexure F to the Board's Report: Nomination and Remuneration Policy", "paragraphs": [
            "Appointment of Directors. The Nomination and Remuneration Committee identifies candidates for the "
            "Board based on their experience, independence and the skills the Board needs. For independent "
            "Directors, the Committee checks that the candidate meets the criteria of independence under the "
            "Companies Act, 2013 and the listing regulations.",
            "Skills the Board needs. The Board has identified the following skills as important for the "
            "Company: agriculture and commodities, food technology and safety, finance and audit, sales and "
            "distribution, technology, and governance. The profiles of the Directors show how these skills are "
            "covered.",
            "Remuneration of executive Directors. The remuneration of the Managing Director and Whole-time "
            "Directors has a fixed part and a variable part. The variable part depends on revenue growth, "
            "EBITDA margin, safety and quality results, and cannot exceed 40% of the fixed part.",
            "Remuneration of non-executive Directors. Non-executive Directors receive sitting fees for meetings "
            "they attend and a commission within the limit of 1% of net profit approved by shareholders.",
            "Senior management. The remuneration of senior management is benchmarked every two years against "
            "food companies of similar size, and is linked to individual and company performance.",
            "Board evaluation. Every year the Board evaluates its own performance, that of its committees and of "
            "each Director, through a questionnaire. Independent Directors meet separately once a year to review "
            "the performance of the Chairman and the non-independent Directors."]},
        {"heading": "Annexure G to the Board's Report: Corporate Social Responsibility Policy", "paragraphs": [
            "Focus areas. The Company's CSR spending is focused on the areas listed in Schedule VII to the "
            "Companies Act, 2013 that are closest to its business: agriculture and farmer welfare, nutrition, "
            "education of girls, water conservation, health, and skill development.",
            "Where we work. Projects are carried out mainly in the districts where the Company has plants or "
            "where its farmer partners live, so that the communities around our operations benefit.",
            "How projects are chosen and monitored. The CSR Committee approves an annual action plan. Each "
            "project has a budget, a timeline and measurable outcomes, and progress is reported to the "
            "Committee every six months. Projects costing more than ₹1 crore are assessed by an independent "
            "agency after completion."]},
    ]


def depot_reviews() -> list[dict]:
    """A short review of each sales depot with its monthly stock and dispatch figures."""
    rng = random.Random(61)
    blocks = [{"page_break": True, "heading": "Depot Operations", "paragraphs": [
        f"Finished goods move from our plants to {len(DEPOTS)} depots, which serve distributors within about "
        "150 km. The tables below show each depot's monthly receipts, dispatches and closing stock in tonnes, "
        "and the average number of days of stock held."]}]
    for depot in DEPOTS:
        rows = []
        stock = rng.uniform(300, 1400)
        for month in MONTHS:
            received = rng.uniform(900, 4200)
            dispatched = received * rng.uniform(0.92, 1.06)
            stock = max(stock + received - dispatched, 120)
            rows.append([month, indian(received), indian(dispatched), indian(stock), f"{stock / dispatched * 30:.1f}"])
        area = rng.randint(18, 64) * 1000
        blocks.append(table_block(
            f"Depot: {depot}", rows, ["Month", "Received (t)", "Dispatched (t)", "Closing stock (t)", "Days of stock"],
            paragraphs=[f"The {depot} depot has {indian(area)} square feet of covered storage and serves "
                        f"{rng.randint(9, 46)} distributors. Order fill rate for the year was {rng.uniform(93, 99.4):.1f}%."]))
    return blocks


def auditors_report(sheet: dict) -> list[dict]:
    return [
        {"page_break": True, "heading": "Independent Auditor's Report", "paragraphs": [
            "To the Members of Vindhya Agro Foods Limited. Report on the audit of the financial statements.",
            "Opinion. We have audited the financial statements of Vindhya Agro Foods Limited, which comprise the "
            "balance sheet as at 31 March 2025, the statement of profit and loss, the statement of changes in "
            "equity and the statement of cash flows for the year then ended, and notes to the financial "
            "statements, including material accounting policy information.",
            "In our opinion and to the best of our information and according to the explanations given to us, "
            "the financial statements give the information required by the Companies Act, 2013 in the manner so "
            "required and give a true and fair view in conformity with the Indian Accounting Standards of the "
            "state of affairs of the Company as at 31 March 2025, and its profit, changes in equity and cash "
            "flows for the year ended on that date.",
            "Basis for opinion. We conducted our audit in accordance with the Standards on Auditing specified "
            "under Section 143(10) of the Act. We are independent of the Company in accordance with the Code of "
            "Ethics issued by the Institute of Chartered Accountants of India, and we have fulfilled our other "
            "ethical responsibilities. We believe that the audit evidence we have obtained is sufficient and "
            "appropriate to provide a basis for our opinion."]},
        {"heading": "Key Audit Matters", "table": {
            "header": ["Key audit matter", "How our audit addressed it"], "widths": [70, 100],
            "rows": [
                ["Valuation of oilseed and crude oil inventory. Inventory of ₹468.30 crore is material, and its "
                 "net realisable value depends on commodity prices after the year end.",
                 "We tested the costing of a sample of items, compared year-end prices with prices realised after "
                 "the year end, and attended the physical stock count at five plants."],
                ["Trade discounts and schemes. Revenue is shown net of distributor schemes, which need estimates "
                 "at the year end.",
                 "We read the scheme circulars, recomputed the year-end accrual for a sample of distributors, and "
                 "compared last year's accrual with the amounts actually settled."],
                ["Uncertain tax positions. The Company has open disputes with tax authorities.",
                 "We read the orders and appeals, discussed them with the Company's tax advisers, and assessed "
                 "whether the disclosures in the notes are adequate."]]}},
        {"heading": "Other Matters", "paragraphs": [
            "Responsibilities of management. The Board of Directors is responsible for preparing financial "
            "statements that give a true and fair view, for maintaining adequate accounting records, and for "
            "designing and operating internal financial controls that work effectively.",
            "Auditor's responsibilities. Our objectives are to obtain reasonable assurance about whether the "
            "financial statements as a whole are free from material misstatement, whether due to fraud or "
            "error, and to issue an auditor's report that includes our opinion.",
            "Report on other legal and regulatory requirements. As required by the Companies (Auditor's Report) "
            "Order, 2020, we give in the Annexure a statement on the matters specified in paragraphs 3 and 4 of "
            "the Order. We have also reported on the adequacy of the internal financial controls with reference "
            "to the financial statements, and found them operating effectively.",
            f"For {sheet['auditors']}. Partner: Ashok Bhandari, Membership No. 074512. Place: Indore. Date: 23 May 2025."]},
        {"heading": "Annexure to the Independent Auditor's Report", "paragraphs": [
            "(i) The Company has maintained proper records of its property, plant and equipment, and these were "
            "physically verified by management during the year under a programme of verification over three "
            "years. The title deeds of all immovable properties are held in the name of the Company.",
            "(ii) Inventory was physically verified by management at reasonable intervals. No discrepancies of "
            "10% or more in the aggregate for each class of inventory were noticed. Quarterly returns filed with "
            "banks for working capital loans agree with the books of account.",
            "(iii) The Company has not made investments in, provided guarantees or security to, or granted loans "
            "to companies, firms or limited liability partnerships, other than loans to employees.",
            "(iv) The Company has complied with the provisions of Sections 185 and 186 of the Act.",
            "(v) The Company has not accepted any deposits from the public.",
            "(vi) We have broadly reviewed the cost records maintained by the Company under Section 148(1) of "
            "the Act and are of the opinion that the prescribed records have been made and maintained.",
            "(vii) The Company has been regular in depositing undisputed statutory dues, including goods and "
            "services tax, provident fund, employees' state insurance and income tax. Disputed dues not deposited "
            "are disclosed in the note on contingent liabilities.",
            "(viii) There were no transactions not recorded in the books that were surrendered or disclosed as "
            "income in tax assessments.",
            "(ix) The Company has not defaulted in the repayment of loans or interest to any lender, and term "
            "loans were applied for the purpose for which they were obtained.",
            "(x) The Company has not raised money by way of an initial public offer or further public offer, or "
            "made a preferential allotment of shares, during the year.",
            "(xi) No fraud by the Company or on the Company has been noticed or reported during the year.",
            "(xii) The Company is not a Nidhi company.",
            "(xiii) Transactions with related parties comply with Sections 177 and 188 of the Act and are "
            "disclosed in the financial statements.",
            "(xiv) The Company has an internal audit system commensurate with its size, and we have considered "
            "the internal audit reports for the year.",
            "(xv) The Company has not entered into non-cash transactions with Directors or persons connected "
            "with them.",
            "(xvi) The Company is not required to be registered under Section 45-IA of the Reserve Bank of "
            "India Act, 1934.",
            "(xvii) The Company has not incurred cash losses in the current or the previous financial year.",
            "(xviii) There has been no resignation of the statutory auditors during the year.",
            "(xix) No material uncertainty exists as on the date of the audit report that the Company is not "
            "capable of meeting its liabilities as and when they fall due within one year.",
            "(xx) There is no unspent amount under sub-section (5) of Section 135 of the Act."]},
    ]


def principles_report() -> list[dict]:
    """The principle-wise section of the business responsibility report."""
    principles = [
        ("Principle 1: Ethics, transparency and accountability",
         "All employees completed the annual training on the Code of Conduct. No fines or penalties were "
         "imposed on the Company, its Directors or key managerial personnel by any regulator during the year."),
        ("Principle 2: Safe and sustainable goods",
         "All plants are certified to FSSC 22000. 38% of packaging by weight was recyclable mono-layer film, "
         "and the Company collected 2,140 tonnes of plastic packaging through registered recyclers under its "
         "extended producer responsibility obligation."),
        ("Principle 3: Well-being of employees",
         "All permanent employees are covered by health insurance, accident insurance and provident fund. "
         "Crèche facilities are available at the four largest plants. Return-to-work rate after parental "
         "leave was 96%."),
        ("Principle 4: Responsiveness to stakeholders",
         "The Company's key stakeholders are farmers, distributors, consumers, employees, shareholders and the "
         "communities around its plants. Each group is engaged through regular meetings, surveys and grievance "
         "channels."),
        ("Principle 5: Human rights",
         "No child labour, forced labour or involuntary labour is used at any plant. Contract workers are paid "
         "at least the minimum wage, and payment through bank accounts is checked every month."),
        ("Principle 6: Protecting the environment",
         "Specific energy use fell by 3.8% and specific water use by 5.1% compared with the previous year. "
         "Three plants have achieved zero liquid discharge."),
        ("Principle 7: Responsible public policy advocacy",
         "The Company is a member of two industry associations for edible oils and food processing. Its "
         "representations during the year were on edible oil import duty and packaging rules."),
        ("Principle 8: Inclusive growth",
         "The farmer partnership programme reached 18,400 farmers. A social impact assessment of the soil-"
         "testing project found an average reduction of 11% in fertiliser use among participating farmers."),
        ("Principle 9: Responsible engagement with consumers",
         "Consumers can reach the Company through a toll-free number, e-mail and WhatsApp. 98.3% of consumer "
         "complaints were resolved within seven days. There were no product recalls during the year."),
    ]
    return [{"page_break": True, "heading": "Principle-wise Performance"}] + [
        {"heading": title, "paragraphs": [text]} for title, text in principles
    ]


def corporate_information(company: dict, sheet: dict) -> list[dict]:
    rows = [
        ["Chairman", sheet["chairman"]], ["Managing Director", company["managing_director"]],
        ["Chief Financial Officer", company["cfo"]], ["Company Secretary", sheet["company_secretary"]],
        ["Statutory auditors", sheet["auditors"]], ["Secretarial auditors", sheet["secretarial_auditor"]],
        ["Cost auditors", "Patel Nandwani & Co., Cost Accountants"],
        ["Bankers", ", ".join(lender[0] for lender in sheet["lenders"])],
        ["Registrar and share transfer agent", "Malwa Registry Services Private Limited, Indore"],
        ["Registered office", company["office"]], ["CIN", company["cin"]], ["Website", company["website"]],
    ]
    return [table_block("Corporate Information", rows, ["", ""], [60, 110])]


def ten_year_record(sheet: dict, fy25: dict) -> list[dict]:
    """Ten years of key figures. The five years before FY21 are worked back from FY21."""
    years = {}
    revenue, pat = sheet["history"]["FY21"]["revenue"], sheet["history"]["FY21"]["pat"]
    for year, growth in zip(["FY20", "FY19", "FY18", "FY17", "FY16"], [1.09, 1.11, 1.08, 1.12, 1.10]):
        revenue, pat = revenue / growth, pat / (growth + 0.02)
        years[year] = (revenue, pat)
    rows = [[y, money(years[y][0]), money(years[y][1])] for y in ["FY16", "FY17", "FY18", "FY19", "FY20"]]
    rows += [[y, money(sheet["history"][y]["revenue"]), money(sheet["history"][y]["pat"])] for y in ["FY21", "FY22", "FY23", "FY24"]]
    rows.append(["FY25", money(fy25["revenue"]), money(fy25["pat"])])
    return [table_block("Ten-Year Financial Record (₹ crore)", rows, ["Year", "Revenue from operations", "Net profit"], [50, 60, 60],
                        ["FY24 net profit in this table is as originally reported; the comparative figures in the "
                         "financial statements follow the current year's classification."])]


def shareholder_reference(sheet: dict) -> list[dict]:
    by_size = [["1 to 500", "38,214", "71.36", "42,18,330", "8.75"], ["501 to 1,000", "7,902", "14.76", "61,04,120", "12.66"],
               ["1,001 to 2,000", "3,866", "7.22", "56,92,445", "11.81"], ["2,001 to 5,000", "2,341", "4.37", "73,47,210", "15.24"],
               ["5,001 to 10,000", "746", "1.39", "52,11,905", "10.81"], ["10,001 and above", "482", "0.90", "1,96,35,990", "40.73"],
               ["Total", "53,551", "100.00", "4,82,10,000", "100.00"]]
    unclaimed = [["2017-18", "21 September 2018", "1.18", "27 October 2025"], ["2018-19", "20 September 2019", "1.42", "26 October 2026"],
                 ["2019-20", "18 September 2020", "0.96", "24 October 2027"], ["2020-21", "24 September 2021", "1.05", "30 October 2028"],
                 ["2021-22", "23 September 2022", "0.88", "29 October 2029"], ["2022-23", "22 September 2023", "0.79", "28 October 2030"],
                 ["2023-24", "20 September 2024", "0.82", "26 October 2031"]]
    capacity = []
    for plant in sheet["plants"]:
        row, current = [plant["name"]], plant["capacity_tpd"]
        values = []
        for year in range(25, 15, -1):
            values.append(current if 2000 + year >= plant["since"] else "-")
            if 2000 + year == 2022 or 2000 + year == 2019:
                current = round(current * 0.8)  # the two expansion rounds
        capacity.append(row + values[::-1])
    return [
        {"page_break": True, "heading": "Shareholder Reference", "paragraphs": [
            "This section gives shareholders information they often ask for. For any query about shares or "
            "dividends, please write to the Registrar, quoting your folio number or DP ID and Client ID."]},
        table_block("Distribution of Shareholding by Size as on 31 March 2025", by_size,
                    ["Shares held", "Shareholders", "% of shareholders", "Shares", "% of shares"]),
        table_block("Installed Capacity by Plant Over Ten Years (tonnes per day)", capacity,
                    ["Plant"] + [f"FY{y}" for y in range(16, 26)], [24] + [14.6] * 10),
        table_block("Calendar of Board Meetings for FY 2025-26 (proposed)", [
            ["Results for the quarter ending 30 June 2025", "By 14 August 2025"],
            ["Results for the quarter ending 30 September 2025", "By 14 November 2025"],
            ["Results for the quarter ending 31 December 2025", "By 14 February 2026"],
            ["Audited results for the year ending 31 March 2026", "By 30 May 2026"],
            ["Annual General Meeting for FY 2025-26", "By 30 September 2026"]],
            ["Event", "Expected date"], [110, 60]),
        table_block("Unclaimed Dividends and Dates of Transfer to the Investor Education and Protection Fund", unclaimed,
                    ["Financial year", "Date of declaration", "Unclaimed amount (₹ lakh)", "Last date to claim"],
                    paragraphs=["Dividends unclaimed for seven years are transferred to the Investor Education and "
                                "Protection Fund set up by the Government of India. Shareholders who have not "
                                "claimed their dividends should contact the Registrar before the dates below."]),
    ]


def glossary() -> list[dict]:
    terms = [
        ["EBITDA", "Earnings before interest, tax, depreciation and amortisation."],
        ["EPS", "Earnings per share: profit for the year divided by the number of equity shares."],
        ["FSSC 22000", "A food safety management certification scheme."],
        ["Kachi ghani", "Mustard oil extracted by cold pressing, without heat."],
        ["Chakki atta", "Whole wheat flour ground in a stone mill."],
        ["LTIFR", "Lost-time injury frequency rate: injuries causing lost work time per million man-hours."],
        ["MRP", "Maximum retail price printed on the pack."],
        ["Scope 1 and Scope 2", "Greenhouse gas emissions from our own fuel use, and from the electricity we buy."],
        ["Zero liquid discharge", "A plant that treats and reuses all its waste water and releases none outside."],
        ["Ind AS", "Indian Accounting Standards notified under the Companies Act, 2013."],
        ["CARO", "Companies (Auditor's Report) Order, 2020."],
        ["BRSR", "Business Responsibility and Sustainability Report."],
    ]
    return [table_block("Glossary", terms, ["Term", "Meaning"], [40, 130])]


def governance(company: dict, sheet: dict) -> list[dict]:
    rng = random.Random(99)
    meeting_dates = ["23 May 2024", "9 August 2024", "14 November 2024", "11 February 2025",
                     "20 March 2025", "28 March 2025"]
    board_rows = [[d["name"], d["category"], d["din"], rng.randint(0, 3), f"{rng.randint(5, 6)} of 6"]
                  for d in sheet["directors"]]
    profiles = [f"{d['name']} ({d['category']}, DIN {d['din']}). {d['profile']}" for d in sheet["directors"]]
    committees = [
        ["Audit Committee", "Sunita Raghuvanshi (Chair), Dr. Shailendra Pratap Chouhan, Vikram Singh Rathore", 5],
        ["Nomination and Remuneration Committee", "Meenakshi Deshmukh (Chair), Sunita Raghuvanshi, Anil Kumar Jain", 3],
        ["Stakeholders' Relationship Committee", "Vikram Singh Rathore (Chair), Rajendra Malviya, Pooja Mittal", 4],
        ["Corporate Social Responsibility Committee", "Dr. Shailendra Pratap Chouhan (Chair), Rajendra Malviya, Meenakshi Deshmukh", 2],
        ["Risk Management Committee", "Prof. Imran Siddiqui (Chair), Kavita Shrivastava, Pooja Mittal", 2],
    ]
    price_rows = []
    price = 448.0
    for month in MONTHS:
        high = price * rng.uniform(1.02, 1.09)
        low = price * rng.uniform(0.91, 0.98)
        price_rows.append([month, f"{high:.2f}", f"{low:.2f}"])
        price = rng.uniform(low, high)
    holding = [["Promoters and promoter group", "2,61,20,138", "54.18"],
               ["Mutual funds", "47,58,327", "9.87"], ["Foreign portfolio investors", "30,95,082", "6.42"],
               ["Bodies corporate", "20,77,851", "4.31"], ["Resident individuals and others", "1,21,58,602", "25.22"],
               ["Total", "4,82,10,000", "100.00"]]
    skills = [[d["name"]] + ["Yes" if rng.random() > 0.45 else "-" for _ in range(6)] for d in sheet["directors"]]
    attendance = []
    for name, members, held in committees:
        for member in members.split(", "):
            attendance.append([name, member.replace(" (Chair)", ""), held, rng.randint(max(held - 1, 1), held)])
    remuneration = []
    for d in sheet["directors"]:
        executive = "Director" in d["category"] and ("Managing" in d["category"] or "Whole-time" in d["category"])
        salary = rng.uniform(180, 320) if executive else 0
        commission = rng.uniform(4, 9) if not executive else 0
        fees = 0 if executive else rng.uniform(3, 7)
        remuneration.append([d["name"], f"{salary:.2f}", f"{commission:.2f}", f"{fees:.2f}",
                             f"{salary + commission + fees:.2f}"])
    agm = sheet["agm"]
    return [
        {"page_break": True, "heading": "Report on Corporate Governance", "paragraphs": [
            "Your Company believes that good governance is the foundation of long-term value. The Board "
            "has nine Directors, of whom five are independent, and is chaired by an independent Director.",
            f"The Board met six times during the year, on {', '.join(meeting_dates[:-1])} and {meeting_dates[-1]}. "
            "The gap between two meetings did not exceed 120 days."]},
        table_block("Composition of the Board and Attendance", board_rows,
                    ["Name", "Category", "DIN", "Other directorships", "Board meetings attended"],
                    [42, 52, 24, 26, 26]),
        {"heading": "Profiles of Directors", "paragraphs": profiles},
        table_block("Skills Matrix of the Board", skills,
                    ["Director", "Agriculture", "Food safety", "Finance", "Sales", "Technology", "Governance"],
                    [46, 22, 22, 20, 20, 20, 20]),
        table_block("Committees of the Board", committees, ["Committee", "Members", "Meetings held"], [52, 98, 20]),
        table_block("Attendance at Committee Meetings", attendance,
                    ["Committee", "Member", "Meetings held", "Meetings attended"], [62, 58, 25, 25]),
        table_block("Remuneration of Directors, FY 2024-25 (₹ lakh)", remuneration,
                    ["Director", "Salary and perquisites", "Commission", "Sitting fees", "Total"], [50, 32, 30, 28, 30]),
        {"heading": "Policies and Codes", "paragraphs": [
            "The Board has adopted a Code of Conduct for Directors and senior management. All of them have "
            "affirmed compliance with the Code for the year.",
            "The Company has a whistle-blower policy under which employees and Directors can report concerns "
            "directly to the Chair of the Audit Committee. Four complaints were received during the year; "
            "all were investigated and closed.",
            "The Company has a policy on the prevention of sexual harassment at the workplace and an Internal "
            "Committee at every plant. Two complaints were received and resolved during the year."]},
        {"heading": "General Shareholder Information", "paragraphs": [
            f"Annual General Meeting: {agm['date']} at {agm['time']} at {agm['venue']}. Book closure: "
            f"{agm['book_closure']} (both days inclusive). Company Secretary and Compliance Officer: "
            f"{sheet['company_secretary']}."]},
        table_block("Monthly Share Price on the Stock Exchange (₹)", price_rows, ["Month", "High", "Low"]),
        table_block("Shareholding Pattern as on 31 March 2025", holding,
                    ["Category", "Number of shares", "Percentage"]),
    ]


def financial_statements(company: dict, sheet: dict, fy25: dict, fy24: dict) -> tuple[list[dict], list[dict]]:
    """The balance sheet, profit and loss statement, cash flow, and the notes behind them."""
    rng = random.Random(7)
    notes: list[dict] = []

    def note(number: int, title: str, paragraphs=None, table=None, header=None, widths=None):
        block = {"heading": f"Note {number}: {title}"}
        if paragraphs:
            block["paragraphs"] = paragraphs
        if table:
            block["table"] = {"header": header, "rows": table}
            if widths:
                block["table"]["widths"] = widths
        notes.append(block)

    # Property, plant and equipment (Note 3). Additions match the capex in the cash flow.
    classes = ["Freehold land", "Buildings", "Plant and machinery", "Furniture and fixtures",
               "Vehicles", "Office equipment", "Computers"]
    opening = split(1012.40, [62, 210, 640, 18, 22, 9, 11])
    additions = split(96.85, [0, 14, 74, 2, 3, 1.5, 2.5])
    disposals = split(8.30, [0, 0, 6, 0.5, 1.2, 0.2, 0.4])
    dep_open = split(412.75, [0, 70, 300, 12, 15, 7, 8.75])
    dep_year = split(fy25["depreciation"] - 1.25, [0, 7.5, 40, 1.5, 2.6, 1.1, 1.9])  # 1.25 is amortisation
    rows, net_total = [], 0.0
    for i, name in enumerate(classes):
        gross = opening[i] + additions[i] - disposals[i]
        dep_close = dep_open[i] + dep_year[i] - (disposals[i] * 0.7 if i else 0)
        net = gross - dep_close
        net_total += net
        rows.append([name, money(opening[i]), money(additions[i]), money(disposals[i]), money(gross),
                     money(dep_close), money(net)])
    ppe = round(net_total, 2)
    cwip, intangibles, investments, other_nca = 31.60, 6.45, 12.50, 18.75

    # Working capital notes.
    inventory = split(468.30, [46, 28, 9, 17])
    receivables = split(212.85, [74, 17, 6, 3])
    other_ca = 41.20

    # Borrowings (Notes 15 and 16) and other liabilities.
    lenders = sheet["lenders"]
    long_term = split(142.60, [3, 2.4, 1.6])
    other_liabilities = {"Deferred tax liabilities": 38.95, "Non-current provisions": 14.30,
                         "Trade payables": 236.75, "Other current liabilities": 58.40, "Current provisions": 9.85}

    # Cash flow gives closing cash; equity from last year's net worth.
    capex = round(sum(additions) + 12.40, 2)  # including movement in capital work in progress
    working_capital_change = -38.65
    cfo = round(fy25["pbt"] + fy25["depreciation"] + fy25["finance"] - fy25["other_income"]
                + working_capital_change - fy25["tax"], 2)
    cfi = round(-capex + fy25["other_income"] + 2.10, 2)
    repayment = -21.40
    dividend_paid = -sheet["fy24_dividend_paid"]
    cff = round(repayment + dividend_paid - fy25["finance"], 2)
    opening_cash = 38.40
    closing_cash = round(opening_cash + cfo + cfi + cff, 2)

    net_worth = round(sheet["history"]["FY24"]["net_worth"] + fy25["pat"] - sheet["fy24_dividend_paid"], 2)
    share_capital = 48.21
    other_equity = round(net_worth - share_capital, 2)

    assets = round(ppe + cwip + intangibles + investments + other_nca + sum(inventory) + sum(receivables)
                   + closing_cash + other_ca, 2)
    # Short-term borrowings are what is left after everything else, so the balance sheet balances.
    short_term = round(assets - net_worth - sum(long_term) - sum(other_liabilities.values()), 2)
    if short_term <= 0:
        raise ValueError("Balance sheet does not work: short-term borrowings would be negative")

    balance_rows = [
        ["Property, plant and equipment", "3", money(ppe)], ["Capital work in progress", "4", money(cwip)],
        ["Intangible assets", "5", money(intangibles)], ["Non-current investments", "6", money(investments)],
        ["Other non-current assets", "7", money(other_nca)], ["Inventories", "9", money(sum(inventory))],
        ["Trade receivables", "10", money(sum(receivables))], ["Cash and cash equivalents", "11", money(closing_cash)],
        ["Other current assets", "12", money(other_ca)], ["Total assets", "", money(assets)],
        ["Equity share capital", "13", money(share_capital)], ["Other equity", "14", money(other_equity)],
        ["Non-current borrowings", "15", money(sum(long_term))],
        ["Deferred tax liabilities (net)", "", money(other_liabilities["Deferred tax liabilities"])],
        ["Non-current provisions", "19", money(other_liabilities["Non-current provisions"])],
        ["Current borrowings", "16", money(short_term)], ["Trade payables", "17", money(other_liabilities["Trade payables"])],
        ["Other current liabilities", "18", money(other_liabilities["Other current liabilities"])],
        ["Current provisions", "19", money(other_liabilities["Current provisions"])],
        ["Total equity and liabilities", "", money(assets)],
    ]
    pl_rows = [[label, note_no, money(fy25[key]), money(fy24[key])] for label, note_no, key in [
        ("Revenue from operations", "20", "revenue"), ("Other income", "21", "other_income"),
        ("Cost of materials consumed", "22", "materials"), ("Employee benefits expense", "23", "employee"),
        ("Finance costs", "24", "finance"), ("Depreciation and amortisation expense", "25", "depreciation"),
        ("Other expenses", "26", "other_exp"), ("Profit before tax", "", "pbt"), ("Tax expense", "", "tax"),
        ("Profit for the year", "", "pat"), ("Basic and diluted earnings per share (₹)", "29", "eps")]]
    cash_rows = [["Net cash from operating activities", money(cfo)], ["Net cash used in investing activities", money(cfi)],
                 ["Net cash used in financing activities", money(cff)], ["Cash and cash equivalents at the beginning of the year", money(opening_cash)],
                 ["Cash and cash equivalents at the end of the year", money(closing_cash)]]
    statements = auditors_report(sheet) + [
        {"page_break": True, "heading": "Balance Sheet as at 31 March 2025",
         "paragraphs": ["(₹ in crore)"], "table": {"header": ["Particulars", "Note", "31 March 2025"],
                                                   "rows": balance_rows, "widths": [110, 20, 40]}},
        {"heading": "Statement of Profit and Loss for the Year Ended 31 March 2025",
         "paragraphs": ["(₹ in crore)"], "table": {"header": ["Particulars", "Note", "FY 2024-25", "FY 2023-24"],
                                                   "rows": pl_rows, "widths": [90, 20, 30, 30]}},
        {"heading": "Cash Flow Statement for the Year Ended 31 March 2025", "paragraphs": ["(₹ in crore)"],
         "table": {"header": ["Particulars", "FY 2024-25"], "rows": cash_rows, "widths": [130, 40]}},
        {"heading": "Statement of Changes in Equity for the Year Ended 31 March 2025", "paragraphs": ["(₹ in crore)"],
         "table": {"header": ["Particulars", "Equity share capital", "Retained earnings", "Total"], "rows": [
             ["Balance at 1 April 2024", money(share_capital), money(round(net_worth - fy25["pat"] + sheet["fy24_dividend_paid"] - share_capital, 2)),
              money(round(net_worth - fy25["pat"] + sheet["fy24_dividend_paid"], 2))],
             ["Profit for the year", "-", money(fy25["pat"]), money(fy25["pat"])],
             ["Dividend paid for FY 2023-24", "-", money(-sheet["fy24_dividend_paid"]), money(-sheet["fy24_dividend_paid"])],
             ["Balance at 31 March 2025", money(share_capital), money(other_equity), money(net_worth)]]}},
        {"paragraphs": [f"For {sheet['auditors']}. For and on behalf of the Board: {sheet['chairman']}, "
                        f"Chairman; {company['managing_director']}, Managing Director; {company['cfo']}, "
                        f"Chief Financial Officer; {sheet['company_secretary']}, Company Secretary. "
                        "Place: Indore. Date: 23 May 2025."]},
    ]

    notes.append({"page_break": True, "heading": "Notes to the Financial Statements"})
    note(1, "Corporate Information", [
        f"{company['name']} is a public limited company incorporated in India in 2003 under the Companies "
        "Act, 1956. Its equity shares are listed on a recognised stock exchange in India. The Company makes "
        "and sells edible oils, packaged flour, and spices and ready mixes."])
    note(2, "Material Accounting Policies", sheet["accounting_policies"])
    note(3, "Property, Plant and Equipment", ["(₹ in crore)"], rows,
         ["Class of asset", "Gross block, 1 April 2024", "Additions", "Disposals", "Gross block, 31 March 2025",
          "Accumulated depreciation", "Net block"], [34, 24, 20, 20, 26, 26, 20])
    note(4, "Capital Work in Progress", [
        f"Capital work in progress of ₹{money(cwip)} crore consists mainly of the new chakki-atta line at "
        "Dewas (₹24.85 crore) and the effluent treatment upgrade at Kota (₹6.75 crore). Both projects are "
        "within their approved cost and timeline."])
    note(5, "Intangible Assets", [
        f"Intangible assets of ₹{money(intangibles)} crore are software licences for the enterprise resource "
        "planning and distributor management systems, amortised over five years. Amortisation for the year "
        "was ₹1.25 crore."])
    note(6, "Non-current Investments", [
        f"Investments of ₹{money(investments)} crore are in units of debt mutual funds, measured at fair value "
        "through profit or loss."])
    note(7, "Other Non-current Assets", [
        f"Other non-current assets of ₹{money(other_nca)} crore include capital advances of ₹11.20 crore and "
        "security deposits with electricity boards of ₹7.55 crore."])
    note(8, "Loans to Employees", [
        "Loans to employees are given under the Company's housing and vehicle loan schemes at 6% per year "
        "and are recovered in monthly instalments from salary."])
    note(9, "Inventories", ["(₹ in crore)"],
         [[k, money(v)] for k, v in zip(["Raw materials (oilseeds, crude oil, wheat, spices)", "Finished goods",
                                         "Packing materials", "Stores and spares"], inventory)],
         ["Category", "31 March 2025"], [130, 40])
    note(10, "Trade Receivables", ["Ageing from the due date of payment (₹ in crore):"],
         [[k, money(v)] for k, v in zip(["Not due", "Less than 6 months", "6 months to 1 year", "More than 1 year"],
                                        receivables)],
         ["Outstanding for", "31 March 2025"], [130, 40])
    note(11, "Cash and Cash Equivalents", [
        f"Cash and cash equivalents of ₹{money(closing_cash)} crore include balances in current accounts and "
        "fixed deposits with an original maturity of up to three months."])
    note(12, "Other Current Assets", [
        f"Other current assets of ₹{money(other_ca)} crore include GST input credit receivable of ₹27.30 "
        "crore and advances to suppliers of ₹13.90 crore."])
    note(13, "Equity Share Capital", [
        "Authorised capital: 6,00,00,000 equity shares of ₹10 each. Issued, subscribed and paid-up: "
        "4,82,10,000 equity shares of ₹10 each, fully paid. Shareholders holding more than 5% of the shares:"],
         [["Anil Kumar Jain", "1,12,45,600", "23.33"], ["Jain Agro Holdings Private Limited", "96,40,000", "20.00"],
          ["Malwa Growth Fund", "29,10,250", "6.04"]],
         ["Name", "Number of shares", "Percentage"])
    note(14, "Other Equity", ["(₹ in crore)"],
         [["Balance at 1 April 2024", money(round(sheet["history"]["FY24"]["net_worth"] - share_capital, 2))],
          ["Profit for the year", money(fy25["pat"])],
          ["Final dividend paid for FY 2023-24", money(-sheet["fy24_dividend_paid"])],
          ["Balance at 31 March 2025", money(other_equity)]],
         ["Particulars", "Retained earnings"], [130, 40])
    note(15, "Non-current Borrowings", ["Secured term loans (₹ in crore):"],
         [[lender, kind, f"{rate:.2f}", money(amount)] for (lender, kind, rate), amount in zip(lenders[:3], long_term)],
         ["Lender", "Facility", "Interest rate (%)", "31 March 2025"])
    note(16, "Current Borrowings", [
        f"Current borrowings of ₹{money(short_term)} crore are working capital loans from "
        f"{lenders[3][0]} at {lenders[3][2]:.2f}% per year, secured by a first charge on inventories and "
        "trade receivables."])
    note(17, "Trade Payables", ["(₹ in crore)"],
         [["Micro and small enterprises", "41.85"], ["Others", money(other_liabilities["Trade payables"] - 41.85)]],
         ["Category", "31 March 2025"], [130, 40])
    note(18, "Other Current Liabilities", [
        f"Other current liabilities of ₹{money(other_liabilities['Other current liabilities'])} crore include "
        "advances from distributors of ₹31.60 crore, statutory dues of ₹14.25 crore and unclaimed dividends "
        "of ₹0.82 crore."])
    note(19, "Provisions", [
        f"Provisions for gratuity and leave encashment are ₹{money(other_liabilities['Non-current provisions'])} "
        f"crore (non-current) and ₹{money(other_liabilities['Current provisions'])} crore (current), based on "
        "an independent actuarial valuation."])
    note(20, "Revenue from Operations", ["(₹ in crore)"],
         [[company["segments"][k], money(v)] for k, v in fy25["segments"].items()] + [["Total", money(fy25["revenue"])]],
         ["Segment", "FY 2024-25"], [130, 40])
    note(21, "Other Income", [
        f"Other income of ₹{money(fy25['other_income'])} crore consists of interest on deposits, gains on "
        "mutual fund units and sale of scrap."])
    materials = split(fy25["materials"], [31, 22, 17, 19, 6, 5])
    note(22, "Cost of Materials Consumed", ["(₹ in crore)"],
         [[k, money(v)] for k, v in zip(["Soybean seed", "Crude palm oil", "Mustard seed", "Wheat",
                                         "Whole spices", "Packing materials"], materials)]
         + [["Total", money(fy25["materials"])]], ["Material", "FY 2024-25"], [130, 40])
    staff = split(fy25["employee"], [81, 9, 6, 4])
    note(23, "Employee Benefits Expense", ["(₹ in crore)"],
         [[k, money(v)] for k, v in zip(["Salaries, wages and bonus", "Contribution to provident and other funds",
                                         "Gratuity", "Staff welfare"], staff)]
         + [["Total", money(fy25["employee"])]], ["Particulars", "FY 2024-25"], [130, 40])
    finance = split(fy25["finance"], [58, 36, 6])
    note(24, "Finance Costs", ["(₹ in crore)"],
         [[k, money(v)] for k, v in zip(["Interest on working capital loans", "Interest on term loans",
                                         "Other borrowing costs"], finance)]
         + [["Total", money(fy25["finance"])]], ["Particulars", "FY 2024-25"], [130, 40])
    note(25, "Depreciation and Amortisation Expense", [
        f"Depreciation on property, plant and equipment was ₹{money(fy25['depreciation'] - 1.25)} crore and "
        f"amortisation of intangible assets was ₹1.25 crore, a total of ₹{money(fy25['depreciation'])} crore."])
    other = split(fy25["other_exp"], [24, 21, 14, 11, 8, 6, 5, 4, 3, 2, 1.5, 0.5])
    note(26, "Other Expenses", ["(₹ in crore)"],
         [[k, money(v)] for k, v in zip(["Freight and forwarding", "Power and fuel", "Advertising and sales promotion",
                                         "Repairs and maintenance", "Rent", "Rates and taxes", "Travelling",
                                         "Insurance", "Legal and professional fees", "Corporate social responsibility",
                                         "Auditors' remuneration", "Miscellaneous"], other)]
         + [["Total", money(fy25["other_exp"])]], ["Particulars", "FY 2024-25"], [130, 40])
    note(27, "Contingent Liabilities and Commitments",
         ["Contingent liabilities not provided for:"] + sheet["contingent_liabilities"]
         + [f"Commitments. {sheet['commitments']}"])
    note(28, "Related Party Disclosures", [
        "Key management personnel: Rajendra Malviya (Managing Director), Kavita Shrivastava (Whole-time "
        "Director and CFO) and Neha Agrawal (Company Secretary). Entity in which a promoter is interested: "
        "Jain Agro Holdings Private Limited."],
         [["Remuneration to key management personnel", "6.84"], ["Sitting fees to non-executive directors", "0.42"],
          ["Rent paid to Jain Agro Holdings Private Limited", "1.20"]],
         ["Transaction", "FY 2024-25 (₹ crore)"], [130, 40])
    note(29, "Earnings per Share", [
        f"Basic and diluted earnings per share are ₹{money(fy25['eps'])}, being the profit for the year of "
        f"₹{money(fy25['pat'])} crore divided by 4,82,10,000 equity shares."])
    note(30, "Segment Information", [
        "The Chief Operating Decision Maker reviews the three segments described in Note 20. All operations "
        "are in India; exports were 3.1% of revenue."])
    note(31, "Financial Risk Management", [
        "The Company is exposed to commodity price, interest rate, credit and liquidity risks. The Risk "
        "Management Committee reviews these risks every quarter. A 1% rise in interest rates would reduce "
        f"profit before tax by about ₹{(sum(long_term) + short_term) * 0.01:.2f} crore."])
    note(32, "Income Tax Reconciliation", ["(₹ in crore)"],
         [["Profit before tax", money(fy25["pbt"])],
          ["Tax at the applicable rate of 25.17%", money(round(fy25["pbt"] * 0.2517, 2))],
          ["Effect of expenses not deductible (CSR and penalties)", "0.48"],
          ["Effect of income taxed at a lower rate", "-0.31"],
          ["Other differences", money(round(fy25["tax"] - round(fy25["pbt"] * 0.2517, 2) - 0.17, 2))],
          ["Tax expense in the statement of profit and loss", money(fy25["tax"])]],
         ["Particulars", "FY 2024-25"], [130, 40])
    note(33, "Leases", [
        "The Company leases depots, the head office and some godowns. Right-of-use assets are included "
        "in buildings in Note 3."],
         [["Depots and godowns", "38", "3 to 9", "4.85"], ["Head office, Indore", "1", "5", "1.20"],
          ["Staff housing at plants", "14", "2 to 5", "0.92"]],
         ["Type of property", "Number of leases", "Lease term (years)", "Annual rent (₹ crore)"])
    note(34, "Employee Benefit Obligations", ["Principal actuarial assumptions for gratuity:"],
         [["Discount rate", "6.95%", "7.20%"], ["Salary escalation rate", "7.00%", "7.00%"],
          ["Attrition rate", "8.00%", "8.00%"], ["Mortality table", "IALM 2012-14", "IALM 2012-14"],
          ["Present value of obligation (₹ crore)", "18.65", "16.90"], ["Fair value of plan assets (₹ crore)", "12.40", "11.05"]],
         ["Assumption", "31 March 2025", "31 March 2024"])
    payables = split(other_liabilities["Trade payables"], [81, 15, 3, 1])
    note(35, "Ageing of Trade Payables", ["Outstanding from the due date of payment (₹ in crore):"],
         [[k, money(v)] for k, v in zip(["Not due", "Less than 1 year", "1 to 2 years", "More than 2 years"], payables)],
         ["Outstanding for", "31 March 2025"], [130, 40])
    current_assets = sum(inventory) + sum(receivables) + closing_cash + other_ca
    current_liabilities = short_term + sum(other_liabilities[k] for k in ["Trade payables", "Other current liabilities", "Current provisions"])
    debt = sum(long_term) + short_term
    ratios = [
        ["Current ratio", f"{current_assets / current_liabilities:.2f}", "1.38", "Higher inventory of seed"],
        ["Debt-equity ratio", f"{debt / net_worth:.2f}", "0.58", "Repayment of term loans"],
        ["Debt service coverage ratio", f"{(fy25['pat'] + fy25['depreciation'] + fy25['finance']) / (fy25['finance'] + 21.40):.2f}", "2.94", "Higher profit"],
        ["Return on equity (%)", f"{fy25['pat'] / net_worth * 100:.2f}", f"{fy24['pat'] / sheet['history']['FY24']['net_worth'] * 100:.2f}", "Higher profit"],
        ["Inventory turnover ratio", f"{fy25['materials'] / sum(inventory):.2f}", "5.21", "No major change"],
        ["Trade receivables turnover ratio", f"{fy25['revenue'] / sum(receivables):.2f}", "13.62", "Faster collections"],
        ["Trade payables turnover ratio", f"{fy25['materials'] / other_liabilities['Trade payables']:.2f}", "9.84", "No major change"],
        ["Net capital turnover ratio", f"{fy25['revenue'] / (current_assets - current_liabilities):.2f}", "11.07", "Higher revenue"],
        ["Net profit ratio (%)", f"{fy25['pat'] / fy25['revenue'] * 100:.2f}", f"{fy24['pat'] / fy24['revenue'] * 100:.2f}", "Higher margin"],
        ["Return on capital employed (%)", f"{(fy25['pbt'] + fy25['finance']) / (net_worth + debt) * 100:.2f}", "11.74", "Higher profit"],
        ["Return on investment (%)", "7.12", "6.85", "Higher yield on debt funds"],
    ]
    note(36, "Financial Ratios", ["Ratios required by Schedule III to the Companies Act, 2013:"], ratios,
         ["Ratio", "FY 2024-25", "FY 2023-24", "Reason for change"], [52, 26, 26, 66])
    note(37, "Capital Management", [
        "The Company manages its capital to keep a debt-equity ratio below 0.75 and to fund growth mainly "
        "from internal accruals. The Board reviews the capital structure every year."])
    note(38, "Events after the Reporting Period", [
        "The new chakki-atta line at Dewas was commissioned on 14 April 2025. There were no other events "
        "after the reporting period that require adjustment or disclosure."])
    return statements, notes


def csr_report(sheet: dict, fy24: dict) -> list[dict]:
    projects = [[p[0], p[1], p[2], f"{p[3]:.2f}"] for p in sheet["csr_projects"]]
    spent = sum(p[3] for p in sheet["csr_projects"])
    required = round(fy24["pbt"] * 0.02 * 100, 2)  # 2% of profit, in ₹ lakh
    return [
        {"page_break": True, "heading": "Annual Report on Corporate Social Responsibility Activities", "paragraphs": [
            "The Company's CSR policy focuses on agriculture, nutrition, education, water conservation and "
            "health in the districts where our plants and farmer partners are located.",
            f"The Company was required to spend ₹{required:.2f} lakh, being 2% of its average net profit. "
            f"It spent ₹{spent:.2f} lakh on the projects below, so there is no unspent amount."]},
        table_block("CSR Projects During the Year", projects,
                    ["Project", "Area", "Location", "Amount spent (₹ lakh)"], [52, 34, 52, 32]),
        table_block("What the Projects Achieved", [
            ["Farmer soil-testing camps", "9,850 soil samples tested; soil health cards given to every farmer"],
            ["Midday meal kitchen support", "Daily meals for 14,200 children in 96 government schools"],
            ["Girls' scholarship programme", "312 girls supported to complete Class 12; 41 joined college"],
            ["Village pond desilting", "Storage capacity of 11 ponds raised by about 2.3 lakh cubic metres"],
            ["Mobile health van", "18,600 patient visits in 64 villages; 1,140 referred for further care"],
            ["Skill centre for food processing", "640 people trained; 452 placed in jobs"],
            ["Tree plantation drive", "21,000 saplings planted with an 83% survival rate after one year"],
            ["Disaster relief after floods", "Dry ration kits for 2,600 families in the Narmada valley"]],
            ["Project", "Outcome"], [60, 110]),
    ]


def sustainability(sheet: dict) -> list[dict]:
    rng = random.Random(23)
    energy = [[p["name"], indian(rng.randint(9000, 46000)), indian(rng.randint(1200, 9800)),
               f"{rng.uniform(0, 18):.1f}"] for p in sheet["plants"]]
    water = [[p["name"], indian(rng.randint(18000, 210000)), f"{rng.uniform(10, 45):.1f}",
              "Yes" if rng.random() > 0.6 else "No"] for p in sheet["plants"]]
    waste = [[p["name"], f"{rng.uniform(40, 900):.1f}", f"{rng.uniform(2, 60):.1f}", f"{rng.uniform(70, 99):.1f}"]
             for p in sheet["plants"]]
    emissions = []
    for p in sheet["plants"]:
        one, two = rng.randint(1500, 26000), rng.randint(3000, 38000)
        emissions.append([p["name"], indian(one), indian(two), indian(one + two), f"{rng.uniform(0.05, 0.4):.3f}"])
    training = [[p["name"], indian(rng.randint(400, 5200)), indian(rng.randint(300, 4100)), indian(rng.randint(600, 7800)),
                 f"{rng.uniform(78, 100):.1f}"] for p in sheet["plants"]]
    workforce = [[p["name"], rng.randint(40, 380), rng.randint(6, 90), rng.randint(30, 300),
                  f"{rng.uniform(12, 34):.1f}", f"{rng.uniform(4, 15):.1f}"] for p in sheet["plants"]]
    return [
        {"page_break": True, "heading": "Business Responsibility and Sustainability Report", "paragraphs": [
            "This report describes the Company's performance on environmental, social and governance "
            "matters for FY 2024-25. It covers all twelve manufacturing plants and the head office.",
            "Our goals for 2030 are to meet 30% of our power need from renewable sources, to recycle at "
            "least 40% of the water we use, and to send no process waste to landfill."]},
        table_block("Energy Use by Plant", energy, ["Plant", "Electricity (MWh)", "Fuel (tonnes of coal equivalent)",
                                                     "Renewable share (%)"]),
        table_block("Water Use by Plant", water, ["Plant", "Water drawn (kL)", "Water recycled (%)",
                                                   "Zero liquid discharge"]),
        table_block("Waste by Plant", waste, ["Plant", "Non-hazardous waste (t)", "Hazardous waste (t)",
                                               "Waste recycled or reused (%)"]),
        table_block("Greenhouse Gas Emissions by Plant (tonnes of CO2 equivalent)", emissions,
                    ["Plant", "Scope 1", "Scope 2", "Total", "Per tonne of product"]),
        table_block("Training by Plant", training,
                    ["Plant", "Safety (hours)", "Food safety (hours)", "Skills (hours)", "Employees trained (%)"]),
        table_block("Workforce by Plant", workforce, ["Plant", "Men", "Women", "Contract workers",
                                                      "Training hours per employee", "Attrition (%)"]),
        {"heading": "Complaints from Stakeholders", "table": {
            "header": ["Stakeholder group", "Received", "Resolved", "Pending at year end"],
            "rows": [["Consumers", 412, 405, 7], ["Distributors and retailers", 96, 94, 2], ["Shareholders", 23, 23, 0],
                     ["Employees and workers", 18, 17, 1], ["Communities near plants", 6, 6, 0]]}},
    ]


def agm_notice(company: dict, sheet: dict) -> list[dict]:
    agm = sheet["agm"]
    items = [f"{i}. {text}" for i, text in enumerate(sheet["agm_resolutions"], start=1)]
    return [
        {"page_break": True, "heading": "Notice of the Annual General Meeting", "paragraphs": [
            f"Notice is hereby given that the {sheet['report_number']} Annual General Meeting of the members of "
            f"{company['name']} will be held on {agm['date']} at {agm['time']} at {agm['venue']}, to transact "
            "the following business:"] + items + [
            "A member entitled to attend and vote at the meeting may appoint a proxy to attend and vote "
            "instead of himself or herself. The proxy form must reach the registered office at least 48 hours "
            "before the meeting.",
            f"The register of members will remain closed from {agm['book_closure']}, both days inclusive.",
            f"By order of the Board, {sheet['company_secretary']}, Company Secretary. Indore, 23 May 2025."]},
        {"heading": "Explanatory Statement under Section 102 of the Companies Act, 2013", "paragraphs": [
            "Item 4. The Board, on the recommendation of the Audit Committee, has appointed Patel Nandwani & Co., "
            "Cost Accountants, as cost auditors for FY 2025-26 at a remuneration of ₹4.50 lakh plus taxes and "
            "out-of-pocket expenses. Under the Companies (Audit and Auditors) Rules, 2014, this remuneration "
            "must be ratified by the shareholders. None of the Directors is interested in this resolution.",
            "Item 5. Ms. Sunita Raghuvanshi was appointed as an Independent Director for a first term of five "
            "years ending on 24 September 2025. Based on her performance evaluation, the Nomination and "
            "Remuneration Committee has recommended her re-appointment for a second term of five years. She "
            "has confirmed that she meets the criteria of independence. Except Ms. Raghuvanshi, none of the "
            "Directors is interested in this resolution, which is proposed as a special resolution.",
            "Voting. Members can vote electronically from 9:00 a.m. on 16 September 2025 to 5:00 p.m. on 18 "
            "September 2025, or at the meeting. The cut-off date for deciding who may vote is 12 September 2025. "
            "The scrutiniser will announce the results within two working days after the meeting."]},
        {"heading": "Proxy Form (Form No. MGT-11)", "paragraphs": [
            "Name of the member(s): ______________________. Registered address: ______________________. "
            "Folio No. or DP ID and Client ID: ______________________.",
            "I/We, being the member(s) of ______ shares of the above named company, hereby appoint "
            "______________________ as my/our proxy to attend and vote for me/us and on my/our behalf at the "
            f"{sheet['report_number']} Annual General Meeting of the Company to be held on {agm['date']}, and at "
            "any adjournment thereof, in respect of the resolutions set out in the notice.",
            "Signed this ____ day of ______ 2025. Signature of shareholder: ____________. Signature of proxy "
            "holder: ____________.",
            "Note: This form must be deposited at the registered office of the Company not less than 48 hours "
            "before the start of the meeting."]},
    ]
