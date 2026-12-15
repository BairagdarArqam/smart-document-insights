"""The fictional annual report of Vindhya Agro Foods for FY 2025-26, as blocks for make_docs.py.

Like a real annual report it is mostly written text: letters, the Board's report, the
management discussion, plant and depot reviews, the governance report, the auditor's
report, notes to the accounts, the CSR and sustainability reports and the AGM notice.
Only a few pages hold tables: the financial highlights and the financial statements.

Every figure comes from fin_company_vindhya.yaml through financials.py. The year's totals
are the sum of the four quarterly reports, and last year's totals are the sum of last
year's quarters. Plant, depot and market details are generated with fixed random seeds,
so every run writes the same report.
"""

import random

from eval.financials import MONTHS, add_up, change, indian, money, results, split, table_block

QUARTERS = ["first", "second", "third", "fourth"]


def para(heading: str | None, paragraphs: list[str], page_break: bool = False) -> dict:
    block: dict = {"paragraphs": paragraphs}
    if heading:
        block["heading"] = heading
    if page_break:
        block["page_break"] = True
    return block


def pct(part: float, whole: float) -> str:
    return f"{part / whole * 100:.1f}%"


# --- Figures --------------------------------------------------------------------------------


def year(company: dict, fy: str) -> dict:
    """A year's totals: the sum of its four quarters."""
    total = add_up([results(company, f"{fy}Q{i}") for i in range(1, 5)])
    total["eps"] = round(total["pat"] / company["shares_crore"], 2)
    return total


def figures(company: dict, sheet: dict) -> dict:
    """Everything the report needs, worked out once so all sections agree."""
    fy26, fy25 = year(company, "FY26"), year(company, "FY25")
    quarters = [results(company, f"FY26Q{i}") for i in range(1, 5)]
    shares = company["shares_crore"]
    dividend = round(sheet["dividend_per_share"] * shares, 2)
    last_dividend = round(sheet["last_year_dividend_per_share"] * shares, 2)
    net_worth_fy25 = round(sheet["history"]["FY24"]["net_worth"] + fy25["pat"] - sheet["fy24_dividend_paid"], 2)
    net_worth = round(net_worth_fy25 + fy26["pat"] - last_dividend, 2)
    f = {"fy26": fy26, "fy25": fy25, "quarters": quarters, "dividend": dividend,
         "last_dividend": last_dividend, "net_worth_fy25": net_worth_fy25, "net_worth": net_worth}
    f.update(balance_sheet(company, sheet, f))
    return f


def balance_sheet(company: dict, sheet: dict, f: dict) -> dict:
    """The balance sheet at 31 March 2026 and the cash flow that leads to it.

    Equity and borrowings are fixed, assets other than cash are fixed, so cash is what
    balances the sheet; the change in working capital in the cash flow is then whatever
    takes last year's cash to this year's. So the statements always agree with each other.
    """
    fy26 = f["fy26"]
    classes = ["Freehold land", "Buildings", "Plant and machinery", "Furniture and fixtures",
               "Vehicles", "Office equipment", "Computers"]
    opening = split(1100.95, [62, 224, 712, 20, 24, 10, 13])
    additions = split(107.90, [9.40, 17.2, 73.6, 1.9, 2.4, 1.3, 2.1])
    disposals = split(6.10, [0, 0, 4.4, 0.3, 1.0, 0.1, 0.3])
    amortisation = 1.40
    dep_open = split(463.40, [0, 78, 337, 13.5, 16.5, 8, 10.4])
    dep_year = split(fy26["depreciation"] - amortisation, [0, 7.9, 44.6, 1.6, 2.7, 1.2, 3.2])
    ppe_rows, ppe = [], 0.0
    for i, name in enumerate(classes):
        gross = opening[i] + additions[i] - disposals[i]
        dep_close = dep_open[i] + dep_year[i] - disposals[i] * 0.72
        ppe += gross - dep_close
        ppe_rows.append((name, opening[i], additions[i], disposals[i], gross, dep_close, gross - dep_close))
    ppe = round(ppe, 2)
    cwip, cwip_open, intangibles, investments, investments_open, other_nca = 22.80, 31.60, 7.10, 18.00, 12.50, 21.40
    inventory = split(486.20, [45, 29, 9, 17])
    receivables = split(226.35, [76, 17, 5, 2])
    other_ca = 45.60

    share_capital = 48.21
    long_term_open, repaid = 142.60, 21.40
    long_term = split(long_term_open - repaid, [3, 2.4, 1.6])
    short_term_open, short_term = 128.30, 104.75
    liabilities = {"Deferred tax liabilities": 41.20, "Non-current provisions": 15.85, "Trade payables": 251.40,
                   "Other current liabilities": 63.75, "Current provisions": 10.60}
    total = round(f["net_worth"] + sum(long_term) + short_term + sum(liabilities.values()), 2)
    non_cash = ppe + cwip + intangibles + investments + other_nca + sum(inventory) + sum(receivables) + other_ca
    cash = round(total - non_cash, 2)
    opening_cash = 52.35

    capex = round(sum(additions) + cwip - cwip_open, 2)
    cfi = round(-capex + 1.85 - (investments - investments_open) + fy26["other_income"], 2)
    cff = round(-repaid - (short_term_open - short_term) - f["last_dividend"] - fy26["finance"], 2)
    cfo = round(cash - opening_cash - cfi - cff, 2)
    before_wc = round(fy26["pbt"] + fy26["depreciation"] + fy26["finance"] - fy26["other_income"], 2)
    wc_change = round(cfo - before_wc + fy26["tax"], 2)
    if cash <= 0 or not -90 < wc_change < 40:
        raise ValueError(f"Balance sheet does not work: cash {cash}, working capital change {wc_change}")
    return {
        "ppe_rows": ppe_rows, "ppe": ppe, "cwip": cwip, "intangibles": intangibles, "amortisation": amortisation,
        "investments": investments, "other_nca": other_nca, "inventory": inventory, "receivables": receivables,
        "other_ca": other_ca, "cash": cash, "opening_cash": opening_cash, "total_assets": total,
        "share_capital": share_capital, "long_term": long_term, "repaid": repaid, "short_term": short_term,
        "short_term_open": short_term_open, "liabilities": liabilities, "capex": capex, "cfo": cfo, "cfi": cfi,
        "cff": cff, "before_wc": before_wc, "wc_change": wc_change,
    }


# --- The report ---------------------------------------------------------------------------


def annual_blocks(company: dict, sheet: dict) -> list[dict]:
    f = figures(company, sheet)
    blocks: list[dict] = []
    blocks += cover(company, sheet)
    blocks += chairman_letter(company, sheet, f)
    blocks += md_review(company, sheet, f)
    blocks += highlights(company, sheet, f)
    blocks += stories()
    blocks += board_report(company, sheet, f)
    blocks += employees_annexure()
    blocks += remuneration_ratios(sheet)
    blocks += board_annexures(company, sheet, f)
    blocks += management_discussion(company, sheet, f)
    blocks += depot_network()
    for plant in sheet["plants"]:
        blocks += plant_review(plant)
    blocks += governance(company, sheet, f)
    blocks += governance_extras(sheet)
    blocks += governance_disclosures(sheet)
    blocks += governance_more()
    blocks += shareholder_extras(sheet)
    blocks += governance_certificates(company, sheet)
    blocks += auditors_report(company, sheet, f)
    blocks += statements(company, sheet, f)
    blocks += notes(company, sheet, f)
    blocks += csr_report(sheet, f)
    blocks += sustainability_report(sheet, f)
    blocks += brsr_plants(sheet)
    blocks += community_by_plant(sheet)
    blocks += LEADERSHIP
    blocks += glossary()
    blocks += ten_year_summary(sheet, f)
    blocks += agm_notice(company, sheet, f)
    blocks += agm_back_matter(sheet)
    return blocks


def cover(company: dict, sheet: dict) -> list[dict]:
    names = ", ".join(d["name"] for d in sheet["directors"])
    lenders = ", ".join(lender[0] for lender in sheet["lenders"])
    plants = ", ".join(p["name"] for p in sheet["plants"][:-1]) + " and " + sheet["plants"][-1]["name"]
    return [
        {"title": company["name"].upper()},
        {"title": f"{sheet['report_number']} Annual Report {sheet['year']}"},
        para(None, [
            f"CIN: {company['cin']}. Registered office: {company['office']}. Website: {company['website']}.",
            "Vindhya Agro Foods makes edible oils, packaged flour, and spices and ready mixes in twelve plants in "
            "central and western India, and sells them under the Vindhya Gold, Annapurna Chakki and Malwa Masala "
            "brands.",
            "Contents: Chairman's letter; Managing Director's review; Financial highlights; Board's report and its "
            "annexures; Management discussion and analysis; Our depot network; Plant reviews; Report on corporate "
            "governance; Independent auditor's report; Financial statements; Notes to the financial statements; "
            "Annual report on CSR activities; Business responsibility and sustainability report; Notice of the "
            "Annual General Meeting.",
        ]),
        para("Corporate Information", [
            f"Board of Directors: {names}.",
            f"Key managerial personnel: {company['managing_director']}, Managing Director; {company['cfo']}, "
            f"Whole-time Director and Chief Financial Officer; {sheet['company_secretary']}, Company Secretary "
            "and Compliance Officer.",
            f"Statutory auditors: {sheet['auditors']}. Secretarial auditors: {sheet['secretarial_auditor']}. "
            f"Cost auditors: {sheet['cost_auditor']}. Internal auditors: Saraf Dhanuka & Associates, Chartered "
            "Accountants.",
            f"Bankers: {lenders}.",
            "Registrar and share transfer agent: Malwa Registry Services Private Limited, 7 Race Course Road, "
            "Indore 452003.",
            f"Plants: {plants}. Head office: {company['office']}.",
        ]),
    ]


def chairman_letter(company: dict, sheet: dict, f: dict) -> list[dict]:
    fy26, fy25 = f["fy26"], f["fy25"]
    return [para("Chairman's Letter", [
        "Dear Shareholders,",
        f"It gives me great pleasure to present the {sheet['report_number']} Annual Report of your Company. "
        f"FY {sheet['year']} tested us in its second quarter and rewarded us in its third. When I look back on "
        "the year as a whole, I see a business that kept its promises to consumers, distributors and farmers "
        "through a difficult monsoon, and that came out of it stronger.",
        f"Revenue from operations grew {change(fy26['revenue'], fy25['revenue'])[3:]} to "
        f"₹{money(fy26['revenue'])} crore and net profit grew {change(fy26['pat'], fy25['pat'])[3:]} to "
        f"₹{money(fy26['pat'])} crore. Every one of our three businesses grew. Packaged Flour and Spices and "
        "Ready Mixes, the two businesses where our brands earn the best margins, together contributed "
        f"{pct(fy26['segments']['flour'] + fy26['segments']['spices'], fy26['revenue'])} of revenue.",
        "The monsoon arrived about two weeks late over western Madhya Pradesh and Rajasthan, and mustard seed "
        "prices rose sharply in July and August. In the same month, floods in the Narmada valley closed roads "
        "and one of our depots. I want to thank the teams at Mandideep, Kota, Jabalpur and Hoshangabad, who "
        "kept supplies moving under hard conditions and who also organised relief for families in the "
        "villages around them.",
        "The festive season that followed was the best in our history. Diwali demand for edible oils, besan "
        "and spice blends was strong, and our festive gift packs sold 1.8 lakh units. Our spices business "
        "crossed ₹130 crore of revenue in a single quarter for the first time.",
        "Your Company's brands are now available in over 1.8 lakh retail outlets across seven states. We "
        "added about 21,000 outlets during the year, most of them in Maharashtra and Chhattisgarh, and our "
        "ready-to-cook mixes reached shelves in modern trade and on quick-commerce platforms in nine cities.",
        "We remain committed to the farmers who supply us. Our farmer partnership programme now covers 19,600 "
        "soybean, mustard and wheat growers across 226 villages, who receive seed advice, soil testing and an "
        "assured purchase price announced before sowing. In a year when prices swung sharply, that assured "
        "price mattered to them, and their loyalty mattered to us.",
        f"The Board has recommended a final dividend of ₹{sheet['dividend_per_share']:.2f} per share, up from "
        f"₹{sheet['last_year_dividend_per_share']:.2f} last year. We have also approved capital expenditure of "
        "₹85 crore for FY 2026-27, mainly for a new spices plant at Akola and a solar plant at Indore, which "
        "will take our share of renewable power past one-fifth.",
        "I thank my colleagues on the Board for their counsel, and our employees, distributors, bankers and "
        "farmer partners for their trust. Most of all, I thank you, our shareholders, for your support. We "
        "look forward to another year of steady, responsible growth.",
        f"{sheet['chairman']}, Chairman. Indore, {sheet['board_date']}.",
    ], page_break=True)]


def md_review(company: dict, sheet: dict, f: dict) -> list[dict]:
    q = f["quarters"]
    fy26, fy25 = f["fy26"], f["fy25"]
    names = company["segments"]
    seg = [
        f"{names[k]} revenue was ₹{money(fy26['segments'][k])} crore, {change(fy26['segments'][k], fy25['segments'][k])}, "
        f"and its result was ₹{money(fy26['segment_results'][k])} crore."
        for k in names
    ]
    return [para("Managing Director's Review", [
        "Dear Shareholders, the year can be told in four quarters, each with its own story.",
        f"In the first quarter, revenue was ₹{money(q[0]['revenue'])} crore. Soft edible oil prices helped us "
        "win shelf space for the one-litre pouch, and the new chakki-atta line at Dewas, commissioned in April, "
        "ran at 71% of its capacity in its very first quarter.",
        f"The second quarter was the hardest. Revenue was ₹{money(q[1]['revenue'])} crore and EBITDA margin "
        f"fell to {q[1]['ebitda_margin']}%. A late monsoon pushed mustard seed prices up 11% between July and "
        "September, and we had bought forward only part of our need. We wrote down mustard seed inventory by "
        "₹3.10 crore, and floods closed our Hoshangabad depot for nine days in August. We learned from this: "
        "the Procurement Committee now reviews forward cover every fortnight during the monsoon months.",
        f"The third quarter was our best ever. Revenue reached ₹{money(q[2]['revenue'])} crore, helped by an "
        "early Diwali and strong demand for oils, besan and spice blends, and a good soybean crop brought "
        f"material costs down. EBITDA margin recovered to {q[2]['ebitda_margin']}%.",
        f"In the fourth quarter, revenue was ₹{money(q[3]['revenue'])} crore and EBITDA margin reached "
        f"{q[3]['ebitda_margin']}%, the highest of the year, as palm oil prices eased and the share of branded "
        "products rose.",
        f"For the year as a whole, EBITDA was ₹{money(fy26['ebitda'])} crore, a margin of "
        f"{fy26['ebitda_margin']}% against {fy25['ebitda_margin']}% last year. " + " ".join(seg),
        "We spent ₹107.90 crore on new assets during the year, including ₹38.60 crore on the Dewas line, a new "
        "line for ready-to-cook mixes at Ratlam, the effluent treatment upgrade at Kota and the land for our "
        f"Akola spices plant. We also repaid ₹{money(f['repaid'])} crore of term loans on schedule, and our "
        "debt fell even as the business grew.",
        "Our people made this year possible. We opened a second skill centre at Jabalpur, and every plant "
        "manager now has a safety objective that is reviewed each month by the Board's Risk Management "
        "Committee. I am also glad to report that we had no product recall during the year.",
        "For FY 2026-27 our priorities are clear: build the Akola spices plant on time and on budget, so that "
        "it starts production by December 2026; take ready-to-cook mixes to every state we serve; and keep "
        "material costs under control through disciplined buying. We plan capital expenditure of ₹85 crore, "
        "funded mainly from internal accruals.",
        f"{company['managing_director']}, Managing Director.",
    ], page_break=True)]


def highlights(company: dict, sheet: dict, f: dict) -> list[dict]:
    fy26, fy25 = f["fy26"], f["fy25"]
    history = dict(sheet["history"])
    history["FY25"] = {"revenue": fy25["revenue"], "ebitda": fy25["ebitda"], "pat": fy25["pat"], "net_worth": f["net_worth_fy25"]}
    history["FY26"] = {"revenue": fy26["revenue"], "ebitda": fy26["ebitda"], "pat": fy26["pat"], "net_worth": f["net_worth"]}
    years = ["FY22", "FY23", "FY24", "FY25", "FY26"]
    rows = [[label] + [money(history[y][key]) for y in years]
            for label, key in [("Revenue from operations", "revenue"), ("EBITDA", "ebitda"),
                               ("Net profit", "pat"), ("Net worth", "net_worth")]]
    rows.append(["EBITDA margin (%)"] + [f"{history[y]['ebitda'] / history[y]['revenue'] * 100:.1f}" for y in years])
    quarter_rows = [[f"Q{i + 1} (ended {company['quarters'][f'FY26Q{i + 1}']['end']})", money(r["revenue"]),
                     money(r["ebitda"]), f"{r['ebitda_margin']}", money(r["pat"])] for i, r in enumerate(f["quarters"])]
    quarter_rows.append(["Full year", money(fy26["revenue"]), money(fy26["ebitda"]), f"{fy26['ebitda_margin']}", money(fy26["pat"])])
    growth = (history["FY26"]["revenue"] / history["FY22"]["revenue"]) ** 0.25 - 1
    return [
        table_block("Financial Highlights: Five Years at a Glance", rows,
                    ["₹ crore", "FY22", "FY23", "FY24", "FY25", "FY26"], [40, 16, 16, 16, 16, 16], [
                        f"Revenue from operations for the year was ₹{money(fy26['revenue'])} crore, "
                        f"{change(fy26['revenue'], fy25['revenue'])} over the previous year. Over four years revenue "
                        f"has grown at a compound rate of {growth * 100:.1f}% a year, and net worth has passed "
                        f"₹1,000 crore."]) | {"page_break": True},
        table_block("Results by Quarter, FY 2025-26 (₹ crore)", quarter_rows,
                    ["Quarter", "Revenue", "EBITDA", "EBITDA margin (%)", "Net profit"], [62, 27, 27, 27, 27], [
                        "The full-year figures are the sum of the four quarters published during the year."]),
    ]


# --- Board's report -------------------------------------------------------------------------

ENERGY_MEASURES = [
    ("replaced {n} old motors with IE3 high-efficiency motors", "motors"),
    ("installed variable frequency drives on the cooling tower fans and the main water pumps", "drives"),
    ("began recovering condensate from the refinery and returning it to the boiler as feed water", "condensate"),
    ("replaced all yard and warehouse lighting with LED fittings controlled by daylight sensors", "lighting"),
    ("insulated {n} metres of steam line and repaired or replaced {m} steam traps", "steam"),
    ("lowered the compressed air pressure from 7.5 to 6.5 bar after fixing leaks found in an ultrasonic survey", "air"),
    ("moved its boiler from coal to briquettes made from soybean husk and other crop residue", "briquettes"),
    ("added a capacitor bank that raised the power factor to 0.99 and removed the penalty charged by the electricity board", "power factor"),
]


def board_report(company: dict, sheet: dict, f: dict) -> list[dict]:
    fy26, fy25 = f["fy26"], f["fy25"]
    rng = random.Random(31)
    energy = []
    for plant in sheet["plants"]:
        text, _ = rng.choice(ENERGY_MEASURES)
        text = text.format(n=rng.randint(18, 64), m=rng.randint(60, 180))
        energy.append(
            f"{plant['name']}. The plant {text}. The saving is about {indian(rng.randint(90, 880))} MWh of "
            f"electricity a year, or ₹{rng.uniform(6, 62):.1f} lakh, for a capital cost of ₹{rng.uniform(3, 48):.1f} lakh."
        )
    return [
        para("Board's Report", [
            "Dear Members,",
            f"Your Directors are pleased to present the {sheet['report_number']} Annual Report of the Company, "
            "together with the audited financial statements for the year ended 31 March 2026.",
        ], page_break=True),
        para("Financial Results", [
            f"Revenue from operations was ₹{money(fy26['revenue'])} crore against ₹{money(fy25['revenue'])} crore "
            f"in the previous year. Other income was ₹{money(fy26['other_income'])} crore. Profit before finance "
            f"costs, depreciation and tax was ₹{money(fy26['ebitda'])} crore. After finance costs of "
            f"₹{money(fy26['finance'])} crore and depreciation of ₹{money(fy26['depreciation'])} crore, profit before "
            f"tax was ₹{money(fy26['pbt'])} crore. Tax expense was ₹{money(fy26['tax'])} crore, leaving a net profit "
            f"of ₹{money(fy26['pat'])} crore against ₹{money(fy25['pat'])} crore last year. Basic earnings per share "
            f"were ₹{money(fy26['eps'])} against ₹{money(fy25['eps'])}.",
        ]),
        para("Dividend", [
            f"The Board is pleased to recommend a final dividend of ₹{sheet['dividend_per_share']:.2f} per equity "
            f"share of ₹10 each for the financial year {sheet['year']}, amounting to ₹{money(f['dividend'])} crore, "
            "subject to the approval of the shareholders at the ensuing Annual General Meeting. The dividend is in "
            "line with the Dividend Distribution Policy given in Annexure E. It will be paid, after deduction of "
            "tax at source, within thirty days of the meeting to shareholders whose names are on the register of "
            "members at the close of the book closure period.",
        ]),
        para("Transfer to Reserves", [
            "The Board has decided to retain the entire amount of profit for the year in retained earnings and "
            "has not transferred any amount to the general reserve.",
        ]),
        para("State of the Company's Affairs", [
            "The Company makes and sells edible oils, packaged flour, and spices and ready mixes. There was no "
            "change in the nature of its business during the year. A detailed review of each business, market "
            "and plant is given in the Management Discussion and Analysis and the plant reviews that follow "
            "this report.",
            "During the year the Company commissioned a new chakki-atta line at Dewas and a new line for "
            "ready-to-cook mixes at Ratlam, completed the upgrade of the effluent treatment plant at Kota, and "
            "bought a 2.5 acre site at Akola for a new spices plant. The Board approved the spices plant at its "
            "meeting in February 2026 at an estimated cost of ₹62 crore.",
        ]),
        para("Share Capital", [
            "The paid-up equity share capital of the Company as on 31 March 2026 was ₹48.21 crore, divided into "
            "4,82,10,000 equity shares of ₹10 each. There was no change in the share capital during the year. "
            "The Company has not issued shares with differential voting rights, sweat equity shares or shares "
            "under any employee stock option scheme.",
        ]),
        para("Borrowings and Credit Rating", [
            f"The Company repaid term loans of ₹{money(f['repaid'])} crore on schedule during the year and reduced "
            f"its working capital borrowings from ₹{money(f['short_term_open'])} crore to "
            f"₹{money(f['short_term'])} crore. A credit rating agency reaffirmed the Company's long-term rating "
            "of A+ with a stable outlook and its short-term rating of A1+ in December 2025.",
        ]),
        para("Deposits, Loans and Investments", [
            "The Company has not accepted any deposits from the public within the meaning of Chapter V of the "
            "Companies Act, 2013. It has not given any loan or guarantee, or provided any security, to any "
            "other body corporate. Its investments are in units of debt mutual funds, details of which are given "
            "in Note 6 to the financial statements.",
            "The Company does not have any subsidiary, joint venture or associate company.",
        ]),
        para("Contracts with Related Parties", [
            "All contracts and arrangements with related parties during the year were in the ordinary course of "
            "business and on an arm's length basis. The only material contract, the lease of the head office "
            "building from Jain Agro Holdings Private Limited, a promoter group company, is described in "
            "Annexure D. No related party transaction required the approval of shareholders.",
        ]),
        para("Directors and Key Managerial Personnel", [
            "At the 22nd Annual General Meeting held on 19 September 2025, the shareholders re-appointed Ms. "
            "Sunita Raghuvanshi as an Independent Director for a second term of five years, and re-appointed Mr. "
            "Anil Kumar Jain, who retired by rotation.",
            "In accordance with the Articles of Association, Mr. Vikram Singh Rathore retires by rotation at the "
            "ensuing Annual General Meeting and, being eligible, seeks re-appointment. The term of "
            "Mr. Rajendra Malviya as Managing Director ends on 30 September 2026. On the recommendation of the "
            "Nomination and Remuneration Committee, the Board has re-appointed Mr. Malviya for a further term of five "
            "years, subject to the approval of the shareholders.",
            "All Independent Directors have declared that they meet the criteria of independence laid down in "
            "the Companies Act, 2013 and the listing regulations. In the opinion of the Board, they are persons "
            "of integrity with the expertise and experience the Company needs.",
            "The Board met six times during the year. Details of the meetings and of the attendance of each "
            "Director are given in the Report on Corporate Governance.",
        ]),
        para("Evaluation of the Board", [
            "The Board carried out an annual evaluation of its own performance, of its committees and of each "
            "Director. A questionnaire prepared by the Nomination and Remuneration Committee covered the "
            "structure of the Board, the quality of information it receives, the conduct of meetings, strategy, "
            "risk oversight and the working of the committees. The Independent Directors met on 20 March 2026 "
            "without the other Directors and reviewed the performance of the Chairman, the non-independent "
            "Directors and the Board as a whole. The results were discussed by the Board, which agreed to give "
            "more time at its meetings to the review of procurement risk.",
        ]),
        para("Directors' Responsibility Statement", [
            "Your Directors confirm that: (a) in preparing the annual accounts, the applicable accounting "
            "standards have been followed and there are no material departures; (b) they have selected "
            "accounting policies, applied them consistently and made judgements and estimates that are "
            "reasonable and prudent, so as to give a true and fair view of the state of affairs of the Company "
            "at the end of the financial year and of its profit for that year; (c) they have taken proper and "
            "sufficient care to maintain adequate accounting records in accordance with the Act, for "
            "safeguarding the assets of the Company and for preventing and detecting fraud and other "
            "irregularities; (d) they have prepared the annual accounts on a going concern basis; (e) they have "
            "laid down internal financial controls that are adequate and were operating effectively; and (f) "
            "they have devised proper systems to ensure compliance with the provisions of all applicable laws, "
            "and these systems are adequate and operating effectively.",
        ]),
        para("Auditors", [
            f"Statutory auditors. {sheet['auditors']} were re-appointed at the 19th Annual General Meeting for a "
            "second term of five years, which ends at the conclusion of the 24th Annual General Meeting. Their "
            "report on the financial statements for the year does not contain any qualification, reservation or "
            "adverse remark, and they have not reported any fraud under Section 143(12) of the Act.",
            f"Cost auditors. The Company maintains cost records as required by the Central Government. The Board "
            f"has appointed {sheet['cost_auditor']} as cost auditors for FY 2026-27, and a resolution to ratify "
            "their remuneration is included in the notice of the meeting.",
            f"Secretarial auditors. The secretarial audit report issued by {sheet['secretarial_auditor']} for the "
            "year is given in Annexure C. It does not contain any qualification or adverse remark.",
            "Internal auditors. Saraf Dhanuka & Associates carried out the internal audit of all plants, depots "
            "and the head office under a plan approved by the Audit Committee.",
        ]),
        para("Risk Management", [
            "The Company has a risk management policy approved by the Board, under which each business and "
            "function identifies its risks, assesses their likelihood and impact, and records the actions taken "
            "to reduce them. The Risk Management Committee reviews the risk register every quarter. The main "
            "risks and the ways the Company manages them are described in the Management Discussion and Analysis.",
        ]),
        para("Vigil Mechanism and Prevention of Sexual Harassment", [
            "The Company has a whistle-blower policy under which Directors and employees can report genuine "
            "concerns directly to the Chair of the Audit Committee, with protection from victimisation. Five "
            "complaints were received during the year; all were investigated and closed.",
            "The Company has a policy on the prevention of sexual harassment at the workplace and an Internal "
            "Committee at every plant and at the head office. Three complaints were received during the year; "
            "all were inquired into and resolved within the time allowed by law, and none was pending at the "
            "end of the year.",
        ]),
        para("Corporate Social Responsibility", [
            "The Company's CSR policy is given in Annexure G and the annual report on CSR activities is attached "
            "to this report. During the year the Company spent more than the amount it was required to spend, "
            "and there is no unspent amount.",
        ]),
        para("Conservation of Energy", [
            "Energy is the Company's third largest cost after raw materials and freight. Every plant has an "
            "energy manager and a target for power and steam use per tonne. The main measures taken during the "
            "year were the following.",
        ] + energy),
        para("Technology Absorption and Research", [
            "The Company's product development laboratory at Indore developed eleven new products during the "
            "year, including the poha mix and upma mix launched in July 2025 and two low-sodium spice blends. "
            "The laboratory also worked with an agricultural university on mustard varieties with higher oil "
            "content suited to the Hadoti region. The Company did not import any technology during the last "
            "three years. Spending on research and development was ₹2.84 crore, or 0.09% of revenue.",
        ]),
        para("Foreign Exchange Earnings and Outgo", [
            "Foreign exchange earned from exports of spices and soybean meal was ₹104.60 crore. Foreign exchange "
            "used, mainly for imports of crude palm and soybean oil, was ₹612.35 crore.",
        ]),
        para("Particulars of Employees", [
            "The ratio of the remuneration of the Managing Director to the median remuneration of employees was "
            "58 to 1, and that of the Whole-time Director and Chief Financial Officer was 39 to 1. The median "
            "remuneration of employees rose by 8.2% during the year, and the average increase in the salaries "
            "of employees other than managerial personnel was 8.6%. The Company had 3,486 permanent employees "
            "on 31 March 2026. The Board confirms that remuneration is as per the Nomination and Remuneration "
            "Policy of the Company.",
        ]),
        para("Other Disclosures", [
            "The annual return of the Company is available on its website. The Company has complied with the "
            "secretarial standards issued by the Institute of Company Secretaries of India. No application was "
            "made and no proceeding is pending under the Insolvency and Bankruptcy Code, 2016. There was no "
            "one-time settlement with any bank or financial institution. No significant or material order was "
            "passed by any regulator, court or tribunal that affects the going concern status of the Company. "
            "There were no material changes affecting the financial position of the Company between the end of "
            "the financial year and the date of this report.",
        ]),
        para("Acknowledgements", [
            "Your Directors thank the Company's customers, distributors, farmer partners, suppliers, bankers, "
            "the Government of India, the governments of the states in which the Company works, and its "
            "shareholders for their continued support. They also place on record their appreciation of the "
            "hard work and commitment of the Company's employees at every level.",
            f"For and on behalf of the Board of Directors, {sheet['chairman']}, Chairman. Indore, {sheet['board_date']}.",
        ]),
    ]


def board_annexures(company: dict, sheet: dict, f: dict) -> list[dict]:
    return [
        para("Annexure C to the Board's Report: Secretarial Audit Report", [
            f"To the Members of {company['name']}. We, {sheet['secretarial_auditor']}, have conducted the "
            "secretarial audit of the compliance with applicable statutory provisions and the adherence to good "
            "corporate practices by the Company for the financial year ended 31 March 2026.",
            "We have examined the books, papers, minute books, forms and returns filed and other records "
            "maintained by the Company under the Companies Act, 2013 and the rules made under it, the "
            "Securities Contracts (Regulation) Act, 1956, the Depositories Act, 1996, and the regulations of "
            "the Securities and Exchange Board of India that apply to the Company.",
            "We have also examined compliance with the laws specifically applicable to the Company, namely the "
            "Food Safety and Standards Act, 2006, the Legal Metrology Act, 2009 and the Essential Commodities "
            "Act, 1955, to the extent of the records shown to us.",
            "During the period under review, the Company has complied with the provisions of the Acts, rules, "
            "regulations and standards mentioned above. The Board is duly constituted with a proper balance "
            "of executive, non-executive and independent Directors, and the changes in its composition during "
            "the year were carried out in compliance with the law.",
            "Adequate notice was given to all Directors for the Board meetings, and agenda and detailed notes "
            "on the agenda were sent at least seven days in advance. Decisions were carried through by "
            "majority, and no Director recorded a dissent. There are adequate systems and processes in the "
            "Company, in line with its size and operations, to monitor and ensure compliance with applicable "
            "laws, rules, regulations and guidelines.",
            "For Mehta Sanghvi & Associates, Company Secretaries. Partner: Ritu Sanghvi, Membership No. F7741. "
            "Place: Indore. Date: 8 May 2026.",
        ], page_break=True),
        para("Annexure D to the Board's Report: Contracts with Related Parties", [
            "Particulars of the material contract with a related party, entered into on an arm's length basis: "
            "the Company has leased its head office building at Indore from Jain Agro Holdings Private Limited, "
            "a promoter group company, for five years from 1 April 2022 at a rent of ₹1.20 crore per year. The "
            "Board approved the lease on 11 February 2022 on the recommendation of the Audit Committee, after "
            "comparing the rent with that of three similar buildings in the same area. No advance has been paid.",
        ], page_break=True),
        para("Annexure E to the Board's Report: Dividend Distribution Policy", [
            "Purpose. This policy sets out how the Board decides the dividend to recommend to shareholders, so "
            "that shareholders know what to expect and the Company keeps enough money for its growth.",
            "Factors the Board considers. The Board looks at the profit for the year, the cash generated by "
            "operations, the capital expenditure planned for the next two years, the level of borrowings, and "
            "any restrictions in loan agreements. It also considers the dividend paid in earlier years, so that "
            "dividends are steady.",
            "Target payout. In normal years the Board aims to pay between 15% and 25% of the profit for the "
            "year as dividend. The Board may pay less in a year of large investment, and will record its reasons.",
            "When no dividend may be paid. The Board will not recommend a dividend if the Company has made a loss "
            "for the year and has no free reserves, or if a lender has a right to block the payment.",
            "Review. The policy is reviewed by the Board every three years, or earlier if the law changes. It "
            "was last reviewed in February 2026, when the target payout range was raised from 12-20% to 15-25%.",
        ], page_break=True),
        para("Annexure F to the Board's Report: Nomination and Remuneration Policy", [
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
            "the performance of the Chairman and the non-independent Directors.",
        ], page_break=True),
        para("Annexure G to the Board's Report: Corporate Social Responsibility Policy", [
            "Focus areas. The Company's CSR spending is focused on the areas listed in Schedule VII to the "
            "Companies Act, 2013 that are closest to its business: agriculture and farmer welfare, nutrition, "
            "education of girls, water conservation, health, and skill development.",
            "Where we work. Projects are carried out mainly in the districts where the Company has plants or "
            "where its farmer partners live, so that the communities around our operations benefit.",
            "How projects are chosen and monitored. The CSR Committee approves an annual action plan. Each "
            "project has a budget, a timeline and measurable outcomes, and progress is reported to the "
            "Committee every six months. Projects costing more than ₹1 crore are assessed by an independent "
            "agency after completion.",
        ], page_break=True),
        para("Annexure H to the Board's Report: Policy on Related Party Transactions", [
            "Approval. Every transaction with a related party needs the prior approval of the Audit Committee, "
            "and only the independent Directors on the Committee may vote on it. The Committee may give an "
            "omnibus approval for repetitive transactions of up to ₹5 crore a year, which is valid for one year.",
            "Material transactions. A transaction is material if, together with earlier transactions with the "
            "same party during the year, it exceeds ₹1,000 crore or 10% of the Company's annual revenue, "
            "whichever is lower. A material transaction also needs the approval of shareholders, and related "
            "parties may not vote on that resolution.",
            "Records. The Company Secretary keeps a register of all related party transactions, which is placed "
            "before the Audit Committee every quarter.",
        ], page_break=True),
    ]


# --- Management discussion and analysis ---------------------------------------------------

STATES = [
    ("Madhya Pradesh", 45.6, "our home market, where every one of our brands is sold in almost every district",
     "Indore, Dewas, Ujjain, Mandideep, Jabalpur, Ratlam, Gwalior and Sagar"),
    ("Maharashtra", 19.8, "our second largest market and the one growing fastest",
     "Butibori and Akola"),
    ("Rajasthan", 10.9, "a market led by mustard oil, where kachi ghani oil from Mandideep and refined oil from Kota both sell well",
     "Kota"),
    ("Chhattisgarh", 10.2, "a flour market first, served from our Raipur and Jabalpur mills",
     "Raipur"),
    ("Gujarat", 6.1, "a market where we sell mainly spices and besan, through modern trade in the larger cities",
     "Ratlam and Indore"),
    ("Uttar Pradesh", 4.8, "a market for kachi ghani mustard oil and spice blends in its southern districts",
     "Mandideep and Gwalior"),
    ("Telangana", 2.6, "our newest market, entered in 2022, where we sell refined soybean oil from Butibori",
     "Butibori"),
]

PRODUCTS = [
    ("Vindhya Gold", "refined soybean oil", "1 litre pouch, 5 litre jar and 15 kg tin", "the brand's largest product by volume"),
    ("Vindhya Gold", "kachi ghani mustard oil", "500 ml and 1 litre bottles and a 5 litre jar", "sold at a premium in eastern Madhya Pradesh and Uttar Pradesh"),
    ("Vindhya Gold", "groundnut oil", "1 litre pouch and 5 litre jar", "popular in Gujarat and western Madhya Pradesh"),
    ("Vindhya Gold", "cotton seed oil", "1 litre pouch and 15 kg tin", "bought mainly by sweet shops and caterers in Vidarbha"),
    ("Vindhya", "vanaspati", "1 kg pack and 15 kg tin", "sold mainly to bakeries and sweet makers"),
    ("Annapurna Chakki", "whole wheat atta", "1 kg, 5 kg and 10 kg packs", "the largest single product of the Company by revenue"),
    ("Annapurna Chakki", "multigrain atta", "1 kg and 5 kg packs", "growing fastest among urban families"),
    ("Annapurna", "sooji, maida and besan", "500 g and 1 kg packs", "staples that share shelf space with our atta"),
    ("Malwa Masala", "turmeric and chilli powder", "100 g, 200 g and 500 g packs", "our straight spices, ground at Ujjain"),
    ("Malwa Masala", "garam masala and kitchen king masala", "50 g and 100 g packs", "the best known of our 18 spice blends"),
    ("Malwa Masala", "poha mix and upma mix", "200 g packs", "the ready-to-cook mixes launched in July 2025"),
    ("Malwa Masala", "festive gift packs", "boxes of six and nine spices", "sold through modern trade and e-commerce during Diwali"),
]

FARMER_DISTRICTS = ["Dewas", "Ujjain", "Sagar", "Kota", "Akola", "Raisen", "Ratlam", "Jabalpur"]
RISKS = [
    ("Commodity price risk", "Prices of soybean, mustard seed, palm oil and wheat can move sharply within weeks, as mustard seed did in the second quarter of this year.",
     "We buy forward for up to 60 days of need, and the Procurement Committee reviews the price outlook every month, and every fortnight during the monsoon."),
    ("Import duty changes", "A change in customs duty on crude edible oil can change the landed cost of our imports overnight.",
     "We keep a balanced mix of imported oil and domestic seed, and review selling prices every week."),
    ("Monsoon and crop risk", "A late or weak monsoon affects the quality and availability of seed and wheat.",
     "We source from several growing regions, and the farmer partnership programme gives us an assured supply from 19,600 farmers."),
    ("Food safety", "Contamination or adulteration would harm consumers and our brands.",
     "All plants are certified to FSSC 22000, and every batch is tested in laboratories accredited by NABL before dispatch."),
    ("Credit risk", "Distributors may delay payments in a weak season.",
     "Each distributor has a credit limit, and 76% of our sales are on advance payment or within 15 days."),
    ("Interest rate risk", "Higher interest rates would increase the cost of our working capital loans.",
     "We hold a mix of fixed and floating rate borrowings, and use surplus cash to repay short-term debt."),
    ("Cyber security", "An attack on our ordering or plant systems could stop supply.",
     "We commission an annual third-party audit, keep daily off-site backups and train all staff who use our systems."),
    ("Talent risk", "Plants in smaller towns find it hard to keep skilled technicians.",
     "We run skill centres at Dewas and Jabalpur and pay a retention bonus to key operators."),
    ("Weather and flood risk", "Heavy rain can close roads, depots and plants, as the floods in the Narmada valley did in August 2025.",
     "Each depot now has a flood plan, and stock in low-lying depots is moved to higher ground when the meteorological department issues a red alert."),
]


def management_discussion(company: dict, sheet: dict, f: dict) -> list[dict]:
    fy26, fy25 = f["fy26"], f["fy25"]
    names = company["segments"]
    rng = random.Random(41)
    segment_text = []
    for k in names:
        by_quarter = ", ".join(f"₹{money(q['segments'][k])} crore in the {QUARTERS[i]} quarter" for i, q in enumerate(f["quarters"]))
        segment_text.append(
            f"{names[k]}. Revenue was ₹{money(fy26['segments'][k])} crore, {change(fy26['segments'][k], fy25['segments'][k])} "
            f"from ₹{money(fy25['segments'][k])} crore, and the segment result was ₹{money(fy26['segment_results'][k])} "
            f"crore, a margin of {pct(fy26['segment_results'][k], fy26['segments'][k])}. By quarter, revenue was {by_quarter}."
        )
    states = []
    for state, share, description, plants in STATES:
        growth = rng.uniform(2.5, 16)
        outlets = rng.randint(4, 70) * 1000 + rng.randint(0, 9) * 100
        distributors = rng.randint(18, 160)
        states.append(
            f"{state}. {state} is {description}. It contributed about {share:.1f}% of revenue, and sales there grew "
            f"about {growth:.1f}% during the year. We reach about {indian(outlets)} retail outlets in the state through "
            f"{distributors} distributors, served from our plants at {plants}. "
            + rng.choice([
                "Our priority for the coming year is to widen the range each outlet carries rather than to add outlets.",
                "Modern trade grew faster than general trade, and now makes up about a tenth of our sales in the state.",
                "We added a new depot and two sales offices in the state during the year.",
                "Sales of the larger family packs grew faster than those of small packs, which helped margins.",
            ]) + " " + rng.choice([
                "Competition from national brands was strongest in the cities, while in the smaller towns our main rivals were local mills.",
                "The festive season accounted for about a third of the year's sales in the state.",
                "We held two meetings with distributors in the state to plan the launch of the ready-to-cook mixes.",
                "Collections were good, and overdue amounts at the year end were lower than a year earlier.",
            ])
        )
    products = [
        f"{brand} {product}, sold in {packs}, is {note}." if i % 2 else f"Under the {brand} brand we sell {product} in {packs}; it is {note}."
        for i, (brand, product, packs, note) in enumerate(PRODUCTS)
    ]
    farmers = []
    for district in FARMER_DISTRICTS:
        villages = rng.randint(18, 38)
        enrolled = villages * rng.randint(70, 105)
        farmers.append(
            f"{district}. {indian(enrolled)} farmers in {villages} villages took part. Average yields of the partner "
            f"farmers were about {rng.uniform(6, 17):.0f}% higher than the district average reported by the state "
            f"agriculture department, and the Company paid them ₹{rng.uniform(18, 96):.2f} crore for their crop."
        )
    risks = [f"{name}. {what} {how}" for name, what, how in RISKS]
    current_ratio = (sum(f["inventory"]) + sum(f["receivables"]) + f["cash"] + f["other_ca"]) / (
        f["short_term"] + f["liabilities"]["Trade payables"] + f["liabilities"]["Other current liabilities"]
        + f["liabilities"]["Current provisions"])
    debt = sum(f["long_term"]) + f["short_term"]
    return [
        para("Management Discussion and Analysis", [
            "This discussion explains the Company's results, its markets and its plans. It should be read with "
            "the financial statements and the notes to them. Some statements are about the future, and actual "
            "results may differ because of changes in commodity prices, the monsoon, government policy and "
            "competition.",
        ], page_break=True),
        para("The Economy", [
            "India's economy grew at about 6.5% in FY 2025-26. Retail inflation stayed within the Reserve Bank's "
            "target band for most of the year, and food inflation eased in the second half as a good kharif crop "
            "reached the market. Rural demand, which had been weak for two years, recovered steadily, helped by "
            "higher farm incomes and government spending on rural roads and housing.",
            "The monsoon was normal for the country as a whole but arrived late over western Madhya Pradesh and "
            "Rajasthan, and heavy rain in August caused floods in the Narmada valley. The late rain delayed "
            "sowing and raised the prices of mustard seed and some pulses for several weeks.",
        ]),
        para("Industry Structure and Developments", [
            "India consumed about 26 million tonnes of edible oil in the oil year ended October 2025, of which "
            "close to 60% was imported. Branded packaged oil continues to gain share from loose oil, especially "
            "in smaller towns, as consumers look for consistent quality. Import duties on crude oils were "
            "unchanged during the year, which gave the industry steadier landed costs than in the year before.",
            "Packaged atta is one of the fastest growing staples categories, as urban households move from "
            "buying wheat and milling it locally to buying branded flour. In central India the shift is still at "
            "an early stage, which gives regional brands with local sourcing a cost and freshness advantage.",
            "The spices market is fragmented, with regional brands holding strong positions in their home "
            "states. Blended spices and ready mixes are growing faster than straight spices as more households "
            "look for convenience, and quick-commerce platforms have become an important channel for them in "
            "the larger cities.",
        ]),
        para("Opportunities and Threats", [
            "Opportunities. Rising incomes in tier-2 and tier-3 towns, the shift from loose to packaged staples, "
            "and the growth of modern trade and quick-commerce platforms all favour regional brands with strong "
            "distribution. Exports of spice blends to the Gulf region, and of soybean meal to South-East Asia, "
            "are further opportunities.",
            "Threats. The main threats are volatile commodity prices, changes in import duties on edible oil, "
            "competition from national brands with larger advertising budgets, and erratic monsoons, which "
            "affect crop quality and availability.",
        ]),
        para("Segment Performance", [text for k, first in zip(names, segment_text) for text in [first] + SEGMENT_DETAIL[k]]),
        para("Markets", [
            f"The Company sold its products in seven states during the year. The paragraphs below describe each "
            "market."] + states),
        para("Brands and Products", [
            "The Company sells 46 stock-keeping units under the Vindhya Gold, Annapurna Chakki and Malwa Masala brands and their sister brands. The main products are described below."
        ] + products),
    ] + product_development() + md_and_a_more() + [
        para("Procurement", [
            "Raw materials make up about four-fifths of our costs, so how and when we buy matters more than "
            "anything else we do. Soybean and mustard seed are bought from farmer producer organisations, from "
            "mandis and from partner farmers; crude palm and soybean oil are imported through the ports of "
            "Kandla and Mundra; and wheat is bought from procurement centres close to our mills.",
            "The second quarter showed the cost of buying too little forward. Since October 2025 the "
            "Procurement Committee has met every fortnight during the monsoon months, and the Company now covers "
            "at least half of its expected mustard seed need for the following two months by the end of June.",
        ]),
        para("Farmer Partnership Programme", [
            "Under the programme, farmers receive certified seed at cost, free soil testing, crop advice by SMS "
            "in Hindi and Marathi, and an assured purchase price announced before sowing. The assured price is a "
            "floor: when the market price is higher, farmers are paid the market price on the day of delivery. "
            "The programme covered 19,600 farmers in 226 villages at the end of the year. Results by district "
            "were as follows."] + farmers),
        para("Quality and Food Safety", [
            "All twelve plants are certified to FSSC 22000 and passed their surveillance audits during the year "
            "without a major non-conformity. Every batch is tested before dispatch, and samples bought from the "
            "market are tested every month to check how our products hold up on the shelf. Consumer complaints "
            "fell to 3.1 per million packs sold, from 3.6 last year, and there was no product recall.",
        ]),
        para("Human Resources", [
            "The Company had 3,486 permanent employees at the end of the year, of whom 15% were women. Employee "
            "turnover fell from 9.6% to 8.9%. The skill centres at Dewas and Jabalpur trained 668 operators and "
            "technicians during the year, including 210 young people from nearby villages. Relations with "
            "employees and their unions remained cordial at all plants, and wage settlements at Indore and Kota "
            "were signed for three years.",
        ]),
        para("Information Technology", [
            "Distributors now place 86% of their orders through the mobile application launched in 2024, and "
            "the average order-to-dispatch time has fallen to 22 hours. During the year we connected the "
            "weighbridges and laboratories of all plants to the enterprise resource planning system, so that "
            "seed is paid for on the quality actually tested, and farmers receive the payment advice by SMS on "
            "the day of delivery.",
        ]),
        para("Risks and Concerns", [
            "The Board's Risk Management Committee reviews the Company's main risks every quarter. They are "
            "described below, with the ways the Company manages them."] + risks),
        para("Internal Control Systems", [
            "The Company has internal control systems suited to its size and the nature of its business. An "
            "independent firm carries out internal audits of all plants and depots under a plan approved by the "
            "Audit Committee, which reviews the findings and the actions taken every quarter. During the year "
            "the statutory auditors tested the internal financial controls over financial reporting and found "
            "them operating effectively.",
        ]),
        para("Key Financial Ratios", [
            f"The current ratio was {current_ratio:.2f} at the end of the year. The debt-equity ratio fell to "
            f"{debt / f['net_worth']:.2f} as term loans were repaid and working capital borrowings reduced. Return "
            f"on equity was {fy26['pat'] / f['net_worth'] * 100:.1f}%, against "
            f"{fy25['pat'] / f['net_worth_fy25'] * 100:.1f}% last year, and the net profit margin rose to "
            f"{pct(fy26['pat'], fy26['revenue'])} from {pct(fy25['pat'], fy25['revenue'])}. The interest coverage "
            f"ratio improved to {fy26['ebitda'] / fy26['finance']:.1f} times. No ratio changed by 25% or more "
            "except the debt-equity ratio, which fell as loans were repaid, and the interest coverage ratio, which "
            "improved because of higher profit and lower finance costs.",
        ]),
        para("Outlook", [
            "We expect demand for branded staples to keep growing in our markets. For FY 2026-27 our priorities "
            "are to build the Akola spices plant and start production by December 2026, to take ready-to-cook "
            "mixes to every state we serve, and to add a 4.2 MW solar plant at Indore.",
        ]),
    ]


DEPOTS = [
    ("Bhopal", "central Madhya Pradesh"), ("Gwalior", "the Chambal region"), ("Rewa", "Vindhya Pradesh and the Baghelkhand region"),
    ("Satna", "the cement towns of the Satna belt"), ("Khandwa", "the Nimar region"), ("Chhindwara", "the Satpura districts"),
    ("Nagpur", "Vidarbha"), ("Amravati", "western Vidarbha"), ("Jalgaon", "Khandesh"), ("Nashik", "north Maharashtra"),
    ("Kota", "the Hadoti region"), ("Ajmer", "central Rajasthan"), ("Bhilwara", "the textile towns of Mewar"),
    ("Raipur", "central Chhattisgarh"), ("Bilaspur", "northern Chhattisgarh"), ("Vadodara", "central Gujarat"),
    ("Jhansi", "Bundelkhand"), ("Hoshangabad", "the Narmada valley"),
]


def depot_network() -> list[dict]:
    """A short review of each sales depot, written from its year's figures."""
    rng = random.Random(61)
    reviews = []
    for depot, region in DEPOTS:
        area = rng.randint(18, 64) * 1000
        received = rng.randint(14, 46) * 1000 + rng.randint(0, 999)
        days = rng.uniform(9, 21)
        fill = rng.uniform(94, 99.4)
        distributors = rng.randint(12, 48)
        text = (f"{depot}. The {depot} depot serves {region}. It has {indian(area)} square feet of covered storage and "
                f"supplies {distributors} distributors. It received {indian(received)} tonnes of finished goods from our "
                f"plants during the year and held, on average, {days:.1f} days of stock. The order fill rate was "
                f"{fill:.1f}%. ")
        if depot == "Hoshangabad":
            text += ("The depot was closed for nine days in August 2025, when the Narmada flooded the low-lying part "
                     "of the town. Stock had been moved to the upper floor the day before, and losses were limited to "
                     "packing materials worth ₹6.2 lakh. Distributors were supplied from Bhopal while it was closed.")
        else:
            text += rng.choice([
                "The depot installed racking during the year, which raised its usable capacity by about a fifth.",
                "Its delivery vans now carry GPS trackers, and distributors can see when their order will arrive.",
                "The depot moved to a larger building in the same area in October, ahead of the festive season.",
                "It had no lost-time injury during the year and passed its food safety audit with no findings.",
                "Damaged stock fell to 0.2% of goods received, the lowest in the network.",
                "Sales of ready-to-cook mixes through the depot grew fastest, from a small base.",
            ]) + " " + rng.choice(DEPOT_EXTRA)
        reviews.append(text)
    return [para("Our Depot Network", [
        f"Finished goods move from our plants to {len(DEPOTS)} depots, which serve distributors within about 150 km. "
        "The depots are leased, and each is run by a depot manager who reports to the regional sales head. The "
        "paragraphs below review each depot's year."] + reviews, page_break=True)]


# --- Plant reviews ---------------------------------------------------------------------------

STOPPAGE_REASONS = [
    "the annual maintenance of the boiler and pressure vessels", "the statutory inspection of the boiler",
    "a failure of grid power from the electricity board", "the breakdown of a main shaft bearing",
    "a shortage of raw material after heavy rain", "the cleaning and calibration of the filling lines",
    "a leak in a steam line", "the replacement of packing machine sealing jaws",
]


def plant_review(plant: dict) -> list[dict]:
    """About a page and a half per plant, written from the plant's year's figures."""
    rng = random.Random(plant["seed"])
    utilisation = rng.uniform(0.64, 0.9)
    output = plant["capacity_tpd"] * 330 * utilisation
    last_year = output * rng.uniform(0.9, 1.03)
    monthly = split(output, [rng.uniform(0.85, 1.15) for _ in MONTHS], 0)
    best = max(range(12), key=lambda i: monthly[i])
    worst = min(range(12), key=lambda i: monthly[i])
    share_a = rng.uniform(0.55, 0.75)
    product_a, product_b = plant["products"]
    sources = split(100, [rng.uniform(0.6, 1.4) for _ in range(4)], 0)
    tested = rng.randint(2400, 4800)
    rejected_h1, rejected_h2 = rng.randint(8, 30), rng.randint(4, 22)
    complaints = rng.randint(3, 40)
    stoppages = rng.sample(STOPPAGE_REASONS, 3)
    stop_hours = rng.randint(60, 220)
    unplanned = rng.randint(10, stop_hours // 3)
    power = rng.uniform(38, 95)
    water = rng.uniform(0.6, 2.4)
    headcount = int(plant["capacity_tpd"] * rng.uniform(0.35, 0.6)) + 40
    contract = int(headcount * rng.uniform(0.4, 0.9))
    women = rng.uniform(6, 22)
    ltifr = rng.uniform(0.0, 0.8)
    training = rng.randint(14, 32)
    maintenance = rng.uniform(1.5, 9) * plant["capacity_tpd"] / 30
    conversion = rng.uniform(900, 4200)

    paragraphs = [
        f"The {plant['name']} plant at {plant['location']} began production in {plant['since']} and has an installed "
        f"capacity of {plant['capacity_tpd']} tonnes per day. It makes {product_a.lower()} and {product_b.lower()}, "
        f"which are sold mainly in {plant['markets']}. {plant['narrative']}",
        f"Production. The plant produced {indian(round(output))} tonnes during the year, against "
        f"{indian(round(last_year))} tonnes in the previous year, {change(output, last_year)}. Average capacity "
        f"utilisation was {utilisation * 100:.1f}%. The busiest month was {MONTHS[best]}, with {indian(monthly[best])} "
        f"tonnes, and the quietest was {MONTHS[worst]}, with {indian(monthly[worst])} tonnes. {product_a} made up "
        f"{share_a * 100:.0f}% of output and {product_b.lower()} the rest.",
        f"Raw materials. About {sources[0]:.0f}% of the plant's raw material came from farmer producer organisations, "
        f"{sources[1]:.0f}% from mandi purchases, {sources[2]:.0f}% from partners in the farmer partnership programme "
        f"and {sources[3]:.0f}% from other suppliers. "
        + rng.choice([
            "The plant held about three weeks of raw material on average, and a little more before the monsoon.",
            "Seed was tested for moisture and oil content at the gate, and payment followed the tested quality.",
            "Arrivals were slow in July and August because of the late monsoon, and picked up from October.",
        ]),
        f"Quality. The plant tested {indian(tested)} batches during the year. The batch rejection rate was "
        f"{rejected_h1 / (tested / 2) * 100:.2f}% in the first half of the year and {rejected_h2 / (tested / 2) * 100:.2f}% "
        f"in the second half. Every rejected batch was reprocessed or destroyed under supervision, and none reached "
        f"the market. The plant received {complaints} consumer complaints, all of which were resolved. "
        + rng.choice([
            "It passed its FSSC 22000 surveillance audit with two minor findings, both closed within a month.",
            "Its laboratory was re-accredited during the year after an assessment of its testing methods.",
            "It passed its FSSC 22000 surveillance audit without any finding.",
        ]),
        f"Reliability and maintenance. The plant was stopped for {stop_hours} hours during the year, of which "
        f"{unplanned} hours were unplanned. The main causes were {stoppages[0]}, {stoppages[1]} and {stoppages[2]}. "
        f"All planned shutdowns were completed within their scheduled time. Maintenance spending was "
        f"₹{maintenance:.1f} lakh.",
        f"Energy and environment. The plant used {power:.1f} kWh of electricity and {water:.2f} kilolitres of water "
        f"per tonne of product. "
        + rng.choice([
            "All effluent was treated in the plant's own treatment plant and the treated water used for gardening.",
            "Treated effluent met the limits set by the pollution control board in every monthly test.",
            "The plant reused about a third of its water after treatment, up from a quarter last year.",
        ]),
        f"People and safety. At the end of the year the plant had {headcount} employees, of whom {women:.0f}% were "
        f"women, and {contract} contract workers. The lost-time injury frequency rate was {ltifr:.2f} per million "
        f"man-hours, and every employee received on average {training} hours of training. "
        + rng.choice([
            "A mock drill for an ammonia leak was held with the district fire service in January.",
            "The plant completed a full year without a reportable injury in March 2026.",
            "Safety committees of workers and managers met every month and closed 41 observations.",
        ]),
    ] + plant_details(plant, monthly, rng) + [
        f"Cost and outlook. The plant's conversion cost was about ₹{indian(conversion)} per tonne. "
        + rng.choice([
            "For the coming year, the plant aims to raise utilisation by three to five points and to cut water use further.",
            "Next year the plant will focus on reducing unplanned stoppages and on training new operators.",
            "The plant expects to run at a higher load next year as demand in its markets grows.",
        ]),
    ]
    return [para(f"Plant Review: {plant['name']}", paragraphs, page_break=True)]


# --- Corporate governance -------------------------------------------------------------------

MEETINGS = [
    ("23 May 2025", "approved the audited financial statements for FY 2024-25, recommended a dividend of ₹3.50 per share, "
     "and approved the notice of the 22nd Annual General Meeting"),
    ("8 August 2025", "approved the results for the first quarter, reviewed the performance of the new Dewas line, and "
     "approved the launch of the poha and upma mixes"),
    ("7 November 2025", "approved the results for the second quarter, reviewed the mustard seed inventory write-down and "
     "the impact of the floods, and changed the procurement policy for the monsoon months"),
    ("12 December 2025", "approved the agreement to buy a 2.5 acre site at Akola for a future spices plant"),
    ("6 February 2026", "approved the results for the third quarter, approved the Akola spices plant at an estimated cost "
     "of ₹62 crore, and revised the Dividend Distribution Policy"),
    ("20 March 2026", "approved the annual operating plan and capital budget for FY 2026-27, and reviewed the risk register"),
]

COMMITTEES = [
    ("Audit Committee", ["Sunita Raghuvanshi", "Dr. Shailendra Pratap Chouhan", "Vikram Singh Rathore"], 5,
     "The Committee oversees the Company's financial reporting and the disclosure of financial information, "
     "recommends the appointment and fees of the statutory, cost and internal auditors, reviews the quarterly and "
     "annual financial statements before they go to the Board, approves transactions with related parties, reviews "
     "the internal audit plan and the findings of the internal auditors, and evaluates internal financial controls "
     "and risk management systems. It also oversees the whistle-blower policy. The Chief Financial Officer, the "
     "statutory auditors and the internal auditors attend its meetings by invitation."),
    ("Nomination and Remuneration Committee", ["Meenakshi Deshmukh", "Sunita Raghuvanshi", "Anil Kumar Jain"], 3,
     "The Committee identifies people qualified to become Directors or senior managers, recommends their appointment "
     "and removal, lays down the criteria for evaluating the Board and its Directors, recommends the remuneration of "
     "Directors and senior management, and plans for the succession of the Managing Director and other key roles. "
     "During the year it recommended the re-appointment of the Managing Director and the variable pay of the "
     "executive Directors for FY 2024-25."),
    ("Stakeholders' Relationship Committee", ["Vikram Singh Rathore", "Rajendra Malviya", "Pooja Mittal"], 4,
     "The Committee looks into the complaints of shareholders about the transfer or transmission of shares, the "
     "non-receipt of annual reports or dividends, and the issue of duplicate share certificates. It also reviews the "
     "service standards of the Registrar and the steps taken to reduce the amount of unclaimed dividends. The "
     "Company received 27 complaints from shareholders during the year, all of which were resolved."),
    ("Corporate Social Responsibility Committee", ["Dr. Shailendra Pratap Chouhan", "Rajendra Malviya", "Meenakshi Deshmukh"], 2,
     "The Committee recommends the CSR policy and the annual action plan to the Board, recommends the amount to be "
     "spent, and monitors the progress of each project. It visited the soil-testing camps in Dewas district and the "
     "midday meal kitchen at Indore during the year."),
    ("Risk Management Committee", ["Prof. Imran Siddiqui", "Kavita Shrivastava", "Pooja Mittal"], 4,
     "The Committee frames and reviews the risk management policy, reviews the risk register every quarter, and "
     "oversees the management of commodity, cyber security, safety and climate risks. After the second quarter it "
     "asked management for a monthly report on forward cover for mustard seed and soybean during the monsoon."),
]


def governance(company: dict, sheet: dict, f: dict) -> list[dict]:
    rng = random.Random(99)
    directors = sheet["directors"]
    profiles = []
    for d in directors:
        others = rng.randint(0, 3)
        attended = 6 if rng.random() > 0.3 else 5
        holding = f"{indian(d['shares'])} shares" if d["shares"] else "none"
        profiles.append(
            f"{d['name']} ({d['category']}, DIN {d['din']}). {d['profile']} On the Board since {d['joined']}. "
            f"Board meetings attended during the year: {attended} of 6. Other directorships in listed companies: "
            f"{others if others else 'none'}. Shares held in the Company: {holding}."
        )
    meetings = [f"{date}: the Board {business}." for date, business in MEETINGS]
    committees = []
    for name, members, held, terms in COMMITTEES:
        attendance = ", ".join(f"{m} attended {held if rng.random() > 0.25 else held - 1}" for m in members)
        committees.append(para(name, [
            terms,
            f"The Committee is chaired by {members[0]} and its other members are {members[1]} and {members[2]}. It met "
            f"{held} times during the year. Of these meetings, {attendance}.",
        ]))
    remuneration = []
    for d in directors:
        executive = "Managing" in d["category"] or "Whole-time" in d["category"]
        if executive:
            salary, variable = rng.uniform(180, 320), rng.uniform(30, 90)
            remuneration.append(f"{d['name']} received a salary and perquisites of ₹{salary:.2f} lakh and variable pay of "
                                f"₹{variable:.2f} lakh, a total of ₹{salary + variable:.2f} lakh.")
        else:
            fees, commission = rng.uniform(3, 7), rng.uniform(4, 9)
            remuneration.append(f"{d['name']} received sitting fees of ₹{fees:.2f} lakh and a commission of "
                                f"₹{commission:.2f} lakh.")
    prices = []
    price = 512.0
    for month in MONTHS:
        high, low = price * rng.uniform(1.02, 1.09), price * rng.uniform(0.91, 0.98)
        prices.append(f"{month}, a high of ₹{high:.2f} and a low of ₹{low:.2f}")
        price = rng.uniform(low, high)
    agm = sheet["agm"]
    return [
        para("Report on Corporate Governance", [
            "Your Company believes that good governance is the foundation of long-term value. It means running "
            "the business openly, treating every shareholder fairly, and keeping the interests of consumers, "
            "farmers, employees and communities in view when decisions are taken. This report describes how the "
            "Company applied these principles during the year, as required by the listing regulations.",
        ], page_break=True),
        para("The Board of Directors", [
            "The Board has nine Directors: two executive Directors, two non-executive Directors and five "
            "independent Directors, of whom three are women. The Chairman is an independent Director. No "
            "Director is related to any other Director. The Board met six times during the year, and the gap "
            "between two meetings did not exceed 120 days. The meetings and their main business were as follows.",
        ] + meetings),
        para("Profiles of Directors", profiles),
        para("Familiarisation of Independent Directors", [
            "New independent Directors spend two days at the head office and at least two plants, meet the "
            "heads of each function, and receive a briefing on the Company's business, its risks and their "
            "duties under the law. During the year the independent Directors visited the Dewas and Ratlam "
            "plants and a group of partner farmers in Ujjain district, and attended a session on new food "
            "labelling rules.",
        ]),
        para("Committees of the Board", [
            "The Board has five committees. Their roles, members and meetings are described below."], page_break=True),
    ] + committees + [
        para("Remuneration of Directors", [
            "The remuneration of the Directors for the year, in ₹ lakh, was as follows. No Director received any "
            "stock options, and no Director has a service contract with a notice period of more than six months.",
        ] + remuneration),
        para("General Meetings", [
            "The 20th, 21st and 22nd Annual General Meetings were held at Hotel Narmada Residency, Indore, on 23 "
            f"September 2023, 20 September 2024 and {agm['last'].split(', ')[1]}. Special resolutions were passed at "
            "the 21st meeting, to approve the borrowing limits of the Company, and at the 22nd meeting, to "
            "re-appoint Ms. Sunita Raghuvanshi as an Independent Director. No resolution was passed by postal "
            "ballot during the year, and none is proposed.",
        ]),
        para("Means of Communication", [
            "Quarterly results are published in one English and one Hindi newspaper and placed on the Company's "
            "website. The Managing Director and the Chief Financial Officer hold a call with investors and "
            "analysts after each quarter's results, and the recordings and transcripts are placed on the website "
            "within two working days.",
        ]),
        {"page_break": True, "heading": "General Shareholder Information", "paragraphs": [
            f"Annual General Meeting: {agm['date']} at {agm['time']} at {agm['venue']}. Book closure: "
            f"{agm['book_closure']}, both days inclusive. Financial year: 1 April to 31 March. Company Secretary "
            f"and Compliance Officer: {sheet['company_secretary']}.",
            "The equity shares of the Company are listed on a recognised stock exchange in India, and the annual "
            "listing fee for FY 2026-27 has been paid. 99.2% of the shares are held in electronic form.",
            "The monthly high and low prices of the Company's shares on the stock exchange during the year were: "
            + "; ".join(prices) + ".",
            "Shareholding pattern on 31 March 2026: promoters and the promoter group held 54.18% of the shares, "
            "mutual funds 10.42%, foreign portfolio investors 6.05%, bodies corporate 4.12%, and resident "
            "individuals and others 25.23%. There were 54,870 shareholders on that date, of whom 71% held 500 "
            "shares or fewer.",
            "Unclaimed dividends. Dividends that remain unclaimed for seven years are transferred to the "
            "Investor Education and Protection Fund. The unclaimed dividend for FY 2018-19, of ₹1.42 lakh, will "
            "be transferred on 26 October 2026. Shareholders who have not claimed their dividends should write "
            "to the Registrar before that date.",
        ]},
        para("Other Disclosures", [
            "There were no materially significant related party transactions that could conflict with the "
            "interests of the Company. No penalty or stricture was imposed on the Company by the stock exchange, "
            "the Securities and Exchange Board of India or any statutory authority on any matter related to "
            "capital markets during the last three years. The Company has complied with all mandatory "
            "requirements of the listing regulations.",
            "The Managing Director and the Chief Financial Officer have certified to the Board that the financial "
            "statements give a true and fair view and that the internal controls over financial reporting are "
            "effective. A certificate from the secretarial auditors confirming compliance with the conditions of "
            "corporate governance is attached to this report.",
        ]),
    ]


# --- Auditor's report ---------------------------------------------------------------------


def auditors_report(company: dict, sheet: dict, f: dict) -> list[dict]:
    return [
        para("Independent Auditor's Report", [
            f"To the Members of {company['name']}. Report on the audit of the financial statements.",
            f"Opinion. We have audited the financial statements of {company['name']}, which comprise the balance "
            "sheet as at 31 March 2026, the statement of profit and loss, the statement of changes in equity and "
            "the statement of cash flows for the year then ended, and notes to the financial statements, "
            "including material accounting policy information.",
            "In our opinion and to the best of our information and according to the explanations given to us, "
            "the financial statements give the information required by the Companies Act, 2013 in the manner so "
            "required and give a true and fair view in conformity with the Indian Accounting Standards of the "
            "state of affairs of the Company as at 31 March 2026, and its profit, changes in equity and cash "
            "flows for the year ended on that date.",
            "Basis for opinion. We conducted our audit in accordance with the Standards on Auditing specified "
            "under Section 143(10) of the Act. We are independent of the Company in accordance with the Code of "
            "Ethics issued by the Institute of Chartered Accountants of India, and we have fulfilled our other "
            "ethical responsibilities. We believe that the audit evidence we have obtained is sufficient and "
            "appropriate to provide a basis for our opinion.",
        ], page_break=True),
        para("Key Audit Matters", [
            "Key audit matters are those that, in our professional judgement, were of most significance in our "
            "audit of the financial statements of the current year.",
            f"Valuation of oilseed and crude oil inventory. Inventory of ₹{money(sum(f['inventory']))} crore is "
            "material, and its net realisable value depends on commodity prices after the year end. During the "
            "year the Company wrote down mustard seed inventory by ₹3.10 crore. We tested the costing of a sample "
            "of items, compared year-end prices with the prices realised after the year end, attended the "
            "physical stock count at five plants, and assessed whether any further write-down was needed.",
            "Trade discounts and schemes. Revenue is shown net of distributor schemes, which need estimates at "
            "the year end. We read the scheme circulars, recomputed the year-end accrual for a sample of "
            "distributors, and compared last year's accrual with the amounts actually settled.",
            "Uncertain tax positions. The Company has open disputes with the tax authorities, described in the "
            "note on contingent liabilities. We read the orders and appeals, discussed them with the Company's "
            "tax advisers, and assessed whether the disclosures in the notes are adequate.",
        ]),
        para("Responsibilities for the Financial Statements", [
            "Responsibilities of management. The Board of Directors is responsible for preparing financial "
            "statements that give a true and fair view, for maintaining adequate accounting records, and for "
            "designing and operating internal financial controls that work effectively. In preparing the "
            "financial statements, management is responsible for assessing the Company's ability to continue as "
            "a going concern.",
            "Auditor's responsibilities. Our objectives are to obtain reasonable assurance about whether the "
            "financial statements as a whole are free from material misstatement, whether due to fraud or "
            "error, and to issue an auditor's report that includes our opinion. Reasonable assurance is a high "
            "level of assurance, but is not a guarantee that an audit will always detect a material "
            "misstatement when it exists.",
            "Report on other legal and regulatory requirements. As required by the Companies (Auditor's Report) "
            "Order, 2020, we give in the Annexure a statement on the matters specified in paragraphs 3 and 4 of "
            "the Order. We have also reported separately on the adequacy of the internal financial controls with "
            "reference to the financial statements, and found them operating effectively.",
            f"For {sheet['auditors']}. Partner: Ashok Bhandari, Membership No. 074512. Place: Indore. Date: "
            f"{sheet['board_date']}.",
        ]),
    ] + auditors_more() + [
        para("Annexure to the Independent Auditor's Report", [
            "(i) The Company has maintained proper records of its property, plant and equipment, and these were "
            "physically verified by management during the year under a programme of verification over three "
            "years. The title deeds of all immovable properties, including the land bought at Akola during the "
            "year, are held in the name of the Company.",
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
            "(xx) There is no unspent amount under sub-section (5) of Section 135 of the Act.",
        ]),
        para("Report on Internal Financial Controls", [
            "We have audited the internal financial controls with reference to the financial statements of the "
            "Company as at 31 March 2026. Management is responsible for establishing and maintaining these "
            "controls, based on the criteria in the Guidance Note issued by the Institute of Chartered "
            "Accountants of India.",
            "Our audit involved obtaining an understanding of the controls, assessing the risk that a material "
            "weakness exists, and testing and evaluating the design and operating effectiveness of the controls "
            "based on that risk. Because of their inherent limitations, internal financial controls may not "
            "prevent or detect all misstatements, whether due to error or fraud.",
            "In our opinion, the Company has, in all material respects, adequate internal financial controls with "
            "reference to the financial statements, and they were operating effectively as at 31 March 2026.",
        ]),
    ]


# --- Financial statements -------------------------------------------------------------------


def statements(company: dict, sheet: dict, f: dict) -> list[dict]:
    fy26, fy25 = f["fy26"], f["fy25"]
    liab = f["liabilities"]
    balance_rows = [
        ["Property, plant and equipment", "3", money(f["ppe"])], ["Capital work in progress", "4", money(f["cwip"])],
        ["Intangible assets", "5", money(f["intangibles"])], ["Non-current investments", "6", money(f["investments"])],
        ["Other non-current assets", "7", money(f["other_nca"])], ["Inventories", "9", money(sum(f["inventory"]))],
        ["Trade receivables", "10", money(sum(f["receivables"]))], ["Cash and cash equivalents", "11", money(f["cash"])],
        ["Other current assets", "12", money(f["other_ca"])], ["Total assets", "", money(f["total_assets"])],
        ["Equity share capital", "13", money(f["share_capital"])],
        ["Other equity", "14", money(round(f["net_worth"] - f["share_capital"], 2))],
        ["Non-current borrowings", "15", money(sum(f["long_term"]))],
        ["Deferred tax liabilities (net)", "", money(liab["Deferred tax liabilities"])],
        ["Non-current provisions", "19", money(liab["Non-current provisions"])],
        ["Current borrowings", "16", money(f["short_term"])], ["Trade payables", "17", money(liab["Trade payables"])],
        ["Other current liabilities", "18", money(liab["Other current liabilities"])],
        ["Current provisions", "19", money(liab["Current provisions"])],
        ["Total equity and liabilities", "", money(f["total_assets"])],
    ]
    pl_rows = [[label, note_no, money(fy26[key]), money(fy25[key])] for label, note_no, key in [
        ("Revenue from operations", "20", "revenue"), ("Other income", "21", "other_income"),
        ("Cost of materials consumed", "22", "materials"), ("Employee benefits expense", "23", "employee"),
        ("Finance costs", "24", "finance"), ("Depreciation and amortisation expense", "25", "depreciation"),
        ("Other expenses", "26", "other_exp"), ("Profit before tax", "", "pbt"), ("Tax expense", "", "tax"),
        ("Profit for the year", "", "pat"), ("Basic and diluted earnings per share (₹)", "29", "eps")]]
    cash_rows = [
        ["Profit before tax", money(fy26["pbt"])],
        ["Add: depreciation and finance costs, less other income", money(round(f["before_wc"] - fy26["pbt"], 2))],
        ["Change in working capital", money(f["wc_change"])], ["Income tax paid", money(-fy26["tax"])],
        ["Net cash from operating activities", money(f["cfo"])], ["Net cash used in investing activities", money(f["cfi"])],
        ["Net cash used in financing activities", money(f["cff"])],
        ["Cash and cash equivalents at the beginning of the year", money(f["opening_cash"])],
        ["Cash and cash equivalents at the end of the year", money(f["cash"])],
    ]
    opening_equity = f["net_worth_fy25"]
    return [
        {"page_break": True, "heading": "Balance Sheet as at 31 March 2026", "paragraphs": ["(₹ in crore)"],
         "table": {"header": ["Particulars", "Note", "31 March 2026"], "rows": balance_rows, "widths": [110, 20, 40]}},
        {"page_break": True, "heading": "Statement of Profit and Loss for the Year Ended 31 March 2026",
         "paragraphs": ["(₹ in crore)"], "table": {"header": ["Particulars", "Note", "FY 2025-26", "FY 2024-25"],
                                                   "rows": pl_rows, "widths": [90, 20, 30, 30]}},
        {"heading": "Statement of Changes in Equity for the Year Ended 31 March 2026", "paragraphs": ["(₹ in crore)"],
         "table": {"header": ["Particulars", "Equity share capital", "Other equity", "Total"], "rows": [
             ["Balance at 1 April 2025", money(f["share_capital"]), money(round(opening_equity - f["share_capital"], 2)), money(opening_equity)],
             ["Profit for the year", "-", money(fy26["pat"]), money(fy26["pat"])],
             ["Dividend paid for FY 2024-25", "-", money(-f["last_dividend"]), money(-f["last_dividend"])],
             ["Balance at 31 March 2026", money(f["share_capital"]), money(round(f["net_worth"] - f["share_capital"], 2)), money(f["net_worth"])]],
             "widths": [70, 34, 33, 33]}},
        {"page_break": True, "heading": "Cash Flow Statement for the Year Ended 31 March 2026", "paragraphs": ["(₹ in crore)"],
         "table": {"header": ["Particulars", "FY 2025-26"], "rows": cash_rows, "widths": [130, 40]}},
        para(None, [f"For {sheet['auditors']}. For and on behalf of the Board: {sheet['chairman']}, Chairman; "
                    f"{company['managing_director']}, Managing Director; {company['cfo']}, Chief Financial Officer; "
                    f"{sheet['company_secretary']}, Company Secretary. Place: Indore. Date: {sheet['board_date']}."]),
    ]


ACCOUNTING_POLICIES = [
    "Basis of preparation. The financial statements have been prepared in accordance with the Indian Accounting "
    "Standards (Ind AS) notified under Section 133 of the Companies Act, 2013, on the historical cost basis except "
    "for certain financial instruments measured at fair value. Amounts are in ₹ crore, rounded to two decimals.",
    "Use of estimates. Preparing the financial statements requires management to make estimates and assumptions "
    "that affect the reported amounts of assets, liabilities, income and expenses. The main estimates are the "
    "useful lives of assets, the net realisable value of inventory, the accrual for distributor schemes, employee "
    "benefit obligations and provisions for disputes. Estimates are reviewed at every reporting date.",
    "Current and non-current classification. An asset or liability is current if it is expected to be realised "
    "or settled within twelve months or within the Company's normal operating cycle, which is taken as twelve months.",
    "Revenue recognition. Revenue from the sale of goods is recognised when control of the goods passes to the "
    "customer, usually on dispatch to distributors. Revenue is shown net of trade discounts, distributor schemes, "
    "returns and goods and services tax. Export sales are recognised when the goods are shipped.",
    "Property, plant and equipment. Assets are stated at cost less accumulated depreciation and impairment. Cost "
    "includes the purchase price, duties and the cost of bringing the asset to working condition. Depreciation is "
    "charged on the straight-line method over the useful lives given in Schedule II to the Companies Act, 2013, "
    "except plant and machinery, which is depreciated over 20 years based on a technical assessment. Freehold "
    "land is not depreciated.",
    "Intangible assets. Software licences are stated at cost less accumulated amortisation and are amortised over "
    "five years.",
    "Leases. At the start of a lease the Company recognises a right-of-use asset and a lease liability at the "
    "present value of the lease payments. Leases of twelve months or less and leases of low-value assets are "
    "charged to profit and loss as the rent is paid.",
    "Inventories. Raw materials and packing materials are valued at the lower of cost and net realisable value, "
    "with cost determined on the weighted average basis. Finished goods include a share of production overheads.",
    "Financial instruments. Trade receivables are measured at the transaction price less an allowance for expected "
    "credit losses. Investments in debt mutual funds are measured at fair value through profit or loss. "
    "Borrowings are measured at amortised cost.",
    "Employee benefits. Gratuity and leave encashment are defined benefit plans, measured each year by an "
    "independent actuary using the projected unit credit method. Contributions to provident fund are charged to "
    "profit and loss as they fall due.",
    "Income tax. The Company has opted for the lower tax rate under Section 115BAA of the Income-tax Act, 1961, at "
    "an effective rate of 25.17%. Deferred tax is recognised on temporary differences between the book and tax "
    "values of assets and liabilities.",
    "Provisions and contingent liabilities. A provision is recognised when the Company has a present obligation "
    "that will probably require an outflow of resources that can be reliably estimated. A possible obligation, or "
    "one whose outflow is not probable, is disclosed as a contingent liability and not provided for.",
    "Foreign currency. Transactions in foreign currency are recorded at the exchange rate on the date of the "
    "transaction. Balances at the year end are restated at the closing rate, and the differences are taken to "
    "profit and loss.",
]


def notes(company: dict, sheet: dict, f: dict) -> list[dict]:
    fy26, fy25 = f["fy26"], f["fy25"]
    liab = f["liabilities"]
    out: list[dict] = [{"page_break": True, "heading": "Notes to the Financial Statements"}]

    def note(number: int, title: str, paragraphs: list[str]) -> None:
        out.append(para(f"Note {number}: {title}", paragraphs))

    ppe_text = [
        f"{name}. Gross block of ₹{money(opening)} crore at the start of the year, additions of ₹{money(added)} crore "
        f"and disposals of ₹{money(removed)} crore, giving ₹{money(gross)} crore at the end of the year. After "
        f"accumulated depreciation of ₹{money(dep)} crore, the net block is ₹{money(net)} crore."
        for name, opening, added, removed, gross, dep, net in f["ppe_rows"]
    ]
    note(1, "Corporate Information", [
        f"{company['name']} is a public limited company incorporated in India in 2003 under the Companies Act, 1956. "
        "Its equity shares are listed on a recognised stock exchange in India. The Company makes and sells edible "
        "oils, packaged flour, and spices and ready mixes. The financial statements were approved by the Board on "
        f"{sheet['board_date']}."])
    note(2, "Material Accounting Policies", ACCOUNTING_POLICIES + MORE_POLICIES)
    note(3, "Property, Plant and Equipment", [
        f"Property, plant and equipment had a net carrying amount of ₹{money(f['ppe'])} crore at 31 March 2026. "
        "Additions during the year include the chakki-atta line at Dewas (₹38.60 crore), the ready-to-cook mix line "
        "at Ratlam, the effluent treatment upgrade at Kota and freehold land at Akola (₹9.40 crore). The movement "
        "in each class of asset was as follows."] + ppe_text + ppe_by_plant(sheet, f))
    note(4, "Capital Work in Progress", [
        f"Capital work in progress of ₹{money(f['cwip'])} crore consists of design and site work for the Akola "
        "spices plant (₹6.15 crore), advances and civil work for the 4.2 MW solar plant at Indore (₹8.65 crore) and "
        "smaller projects at other plants (₹8.00 crore). The projects that were in progress last year, the Dewas "
        "line and the Kota effluent treatment plant, were completed and capitalised during the year."])
    note(5, "Intangible Assets", [
        f"Intangible assets of ₹{money(f['intangibles'])} crore are software licences for the enterprise resource "
        f"planning and distributor management systems. Amortisation for the year was ₹{money(f['amortisation'])} crore."])
    note(6, "Non-current Investments", [
        f"Investments of ₹{money(f['investments'])} crore are in units of debt mutual funds, measured at fair value "
        "through profit or loss. Gains of ₹0.94 crore on these units are included in other income."])
    note(7, "Other Non-current Assets", [
        f"Other non-current assets of ₹{money(f['other_nca'])} crore include capital advances of ₹12.85 crore, "
        "mainly for the solar plant at Indore, and security deposits with electricity boards of ₹8.55 crore."])
    note(8, "Loans to Employees", [
        "Loans to employees are given under the Company's housing and vehicle loan schemes at 6% per year and are "
        "recovered in monthly instalments from salary. Loans outstanding at the year end were ₹1.85 crore."])
    inv = f["inventory"]
    note(9, "Inventories", [
        f"Inventories of ₹{money(sum(inv))} crore consist of raw materials (oilseeds, crude oil, wheat and whole "
        f"spices) of ₹{money(inv[0])} crore, finished goods of ₹{money(inv[1])} crore, packing materials of "
        f"₹{money(inv[2])} crore, and stores and spares of ₹{money(inv[3])} crore. During the year mustard seed was "
        "written down by ₹3.10 crore to its net realisable value; the write-down is included in the cost of "
        "materials consumed."] + inventory_by_location(sheet, f))
    rec = f["receivables"]
    note(10, "Trade Receivables", [
        f"Trade receivables of ₹{money(sum(rec))} crore are unsecured and considered good. Of these, "
        f"₹{money(rec[0])} crore were not yet due, ₹{money(rec[1])} crore were overdue by less than six months, "
        f"₹{money(rec[2])} crore by six months to a year, and ₹{money(rec[3])} crore by more than a year. The "
        "allowance for expected credit losses is ₹1.35 crore."])
    note(11, "Cash and Cash Equivalents", [
        f"Cash and cash equivalents of ₹{money(f['cash'])} crore include balances in current accounts and fixed "
        "deposits with an original maturity of up to three months."])
    note(12, "Other Current Assets", [
        f"Other current assets of ₹{money(f['other_ca'])} crore include GST input credit receivable of ₹29.75 crore "
        "and advances to suppliers of ₹15.85 crore."])
    note(13, "Equity Share Capital", [
        "Authorised capital: 6,00,00,000 equity shares of ₹10 each. Issued, subscribed and paid-up: 4,82,10,000 "
        "equity shares of ₹10 each, fully paid. Each share carries one vote. Shareholders holding more than 5% of "
        "the shares at the year end were Anil Kumar Jain (1,12,45,600 shares, 23.33%), Jain Agro Holdings Private "
        "Limited (96,40,000 shares, 20.00%) and Malwa Growth Fund (29,10,250 shares, 6.04%)."])
    note(14, "Other Equity", [
        f"Other equity consists of retained earnings. It was ₹{money(round(f['net_worth_fy25'] - f['share_capital'], 2))} "
        f"crore at 1 April 2025. The profit for the year of ₹{money(fy26['pat'])} crore was added, and the dividend "
        f"of ₹{money(f['last_dividend'])} crore paid for FY 2024-25 was deducted, giving "
        f"₹{money(round(f['net_worth'] - f['share_capital'], 2))} crore at 31 March 2026."])
    lenders = sheet["lenders"]
    note(15, "Non-current Borrowings", [
        "Secured term loans, repayable in quarterly instalments and secured by a first charge on the property, "
        "plant and equipment of the plants they financed: "
        + "; ".join(f"{lender} at {rate:.2f}% per year, ₹{money(amount)} crore" for (lender, _, rate), amount
                    in zip(lenders[:3], f["long_term"]))
        + f". Instalments of ₹{money(f['repaid'])} crore were repaid during the year."])
    note(16, "Current Borrowings", [
        f"Current borrowings of ₹{money(f['short_term'])} crore are working capital loans from {lenders[3][0]} at "
        f"{lenders[3][2]:.2f}% per year, secured by a first charge on inventories and trade receivables."])
    note(17, "Trade Payables", [
        f"Trade payables of ₹{money(liab['Trade payables'])} crore include ₹44.10 crore due to micro and small "
        "enterprises, all of which was paid within the 45 days allowed by law. No interest was payable to them."])
    note(18, "Other Current Liabilities", [
        f"Other current liabilities of ₹{money(liab['Other current liabilities'])} crore include advances from "
        "distributors of ₹34.85 crore, statutory dues of ₹15.10 crore and unclaimed dividends of ₹0.07 crore."])
    note(19, "Provisions", [
        f"Provisions for gratuity and leave encashment are ₹{money(liab['Non-current provisions'])} crore "
        f"(non-current) and ₹{money(liab['Current provisions'])} crore (current), based on an independent actuarial "
        "valuation that assumes a discount rate of 6.85% and salary growth of 7.00% a year."])
    note(20, "Revenue from Operations", [
        "Revenue from operations by segment was: "
        + "; ".join(f"{company['segments'][k]} ₹{money(v)} crore (last year ₹{money(fy25['segments'][k])} crore)"
                    for k, v in fy26["segments"].items())
        + f"; a total of ₹{money(fy26['revenue'])} crore."] + revenue_by_channel(f))
    note(21, "Other Income", [
        f"Other income of ₹{money(fy26['other_income'])} crore consists of interest on deposits, gains on mutual "
        "fund units and the sale of scrap."])
    materials = split(fy26["materials"], [31, 22, 17, 19, 6, 5])
    note(22, "Cost of Materials Consumed", [
        f"Materials consumed cost ₹{money(fy26['materials'])} crore, or {pct(fy26['materials'], fy26['revenue'])} of "
        "revenue: " + "; ".join(f"{k} ₹{money(v)} crore" for k, v in zip(
            ["soybean seed", "crude palm oil", "mustard seed", "wheat", "whole spices", "packing materials"], materials)) + "."])
    staff = split(fy26["employee"], [81, 9, 6, 4])
    note(23, "Employee Benefits Expense", [
        f"Employee benefits expense of ₹{money(fy26['employee'])} crore consists of salaries, wages and bonus of "
        f"₹{money(staff[0])} crore, contributions to provident and other funds of ₹{money(staff[1])} crore, gratuity of "
        f"₹{money(staff[2])} crore and staff welfare of ₹{money(staff[3])} crore."])
    finance = split(fy26["finance"], [58, 36, 6])
    note(24, "Finance Costs", [
        f"Finance costs of ₹{money(fy26['finance'])} crore consist of interest on working capital loans of "
        f"₹{money(finance[0])} crore, interest on term loans of ₹{money(finance[1])} crore and other borrowing costs of "
        f"₹{money(finance[2])} crore."])
    note(25, "Depreciation and Amortisation Expense", [
        f"Depreciation on property, plant and equipment was ₹{money(fy26['depreciation'] - f['amortisation'])} crore "
        f"and amortisation of intangible assets was ₹{money(f['amortisation'])} crore, a total of "
        f"₹{money(fy26['depreciation'])} crore."])
    other = split(fy26["other_exp"], [24, 21, 14, 11, 8, 6, 5, 4, 3, 2, 1.5, 0.5])
    note(26, "Other Expenses", [
        f"Other expenses of ₹{money(fy26['other_exp'])} crore include "
        + "; ".join(f"{k} ₹{money(v)} crore" for k, v in zip(
            ["freight and forwarding", "power and fuel", "advertising and sales promotion", "repairs and maintenance",
             "rent", "rates and taxes", "travelling", "insurance", "legal and professional fees",
             "corporate social responsibility", "auditors' remuneration", "miscellaneous expenses"], other)) + "."])
    note(27, "Contingent Liabilities and Commitments",
         ["Contingent liabilities not provided for:"] + sheet["contingent_liabilities"]
         + ["Commitments. Estimated amount of contracts remaining to be executed on capital account and not "
            "provided for, net of advances, ₹31.80 crore (previous year ₹27.45 crore), mainly for the solar plant "
            "at Indore."])
    note(28, "Related Party Disclosures", [
        "Key management personnel: Rajendra Malviya (Managing Director), Kavita Shrivastava (Whole-time Director and "
        "Chief Financial Officer) and Neha Agrawal (Company Secretary). Entity in which a promoter is interested: Jain "
        "Agro Holdings Private Limited. Transactions during the year: remuneration to key management personnel ₹7.26 "
        "crore; sitting fees and commission to non-executive Directors ₹0.71 crore; rent paid to Jain Agro Holdings "
        "Private Limited ₹1.20 crore. No amount is outstanding from any related party."] + KMP_MORE)
    note(29, "Earnings per Share", [
        f"Basic and diluted earnings per share are ₹{money(fy26['eps'])} (last year ₹{money(fy25['eps'])}), being the "
        f"profit for the year of ₹{money(fy26['pat'])} crore divided by 4,82,10,000 equity shares."])
    note(30, "Segment Information", [
        "The Chief Operating Decision Maker reviews the three segments described in Note 20. All operations are in "
        f"India; exports were {pct(104.60, fy26['revenue'])} of revenue. No single customer contributed 10% or more of revenue."] + SEGMENT_MORE)
    note(31, "Financial Risk Management", [
        "The Company is exposed to commodity price, interest rate, credit and liquidity risks. The Risk Management "
        "Committee reviews these risks every quarter. A 1% rise in interest rates would reduce profit before tax by "
        f"about ₹{(sum(f['long_term']) + f['short_term']) * 0.01:.2f} crore. A 5% rise in the price of crude palm oil "
        "that could not be passed on to consumers would reduce profit before tax by about ₹28 crore."] + RISK_NOTE)
    tax_at_rate = round(fy26["pbt"] * 0.2517, 2)
    note(32, "Income Tax", [
        f"Tax at the applicable rate of 25.17% on the profit before tax of ₹{money(fy26['pbt'])} crore would be "
        f"₹{money(tax_at_rate)} crore. The tax expense in the statement of profit and loss is ₹{money(fy26['tax'])} "
        f"crore; the difference of ₹{money(round(fy26['tax'] - tax_at_rate, 2))} crore comes from expenses that are "
        "not deductible, such as CSR spending, and from income taxed at a lower rate."] + TAX_MORE)
    note(33, "Leases", [
        "The Company leases 38 depots and godowns for three to nine years, its head office at Indore for five years, "
        "and staff housing at 14 plant locations for two to five years. Right-of-use assets are included in buildings "
        "in Note 3. Rent for short-term leases charged to profit and loss was ₹2.15 crore."])
    note(34, "Employee Benefit Obligations", [
        "The present value of the gratuity obligation was ₹20.40 crore (last year ₹18.65 crore) and the fair value "
        "of plan assets was ₹13.85 crore (last year ₹12.40 crore). The main assumptions were a discount rate of "
        "6.85% (last year 6.95%), salary growth of 7.00% and attrition of 8.00% a year, with mortality as per the "
        "IALM 2012-14 table."] + BENEFITS_MORE)
    note(35, "Events after the Reporting Period", [
        f"The Board has recommended a final dividend of ₹{sheet['dividend_per_share']:.2f} per share, amounting to "
        f"₹{money(f['dividend'])} crore, which will be paid after approval by the shareholders and has not been "
        "recognised as a liability. There were no other events after the reporting period that require adjustment "
        "or disclosure."])
    out += extra_notes(company, sheet, f, start=36)
    return out


# --- CSR and sustainability -----------------------------------------------------------------


def csr_report(sheet: dict, f: dict) -> list[dict]:
    profits = [sheet["pbt_for_csr"]["FY23"], sheet["pbt_for_csr"]["FY24"], f["fy25"]["pbt"]]
    required = round(sum(profits) / 3 * 0.02 * 100, 2)  # 2% of the average profit, in ₹ lakh
    spent = round(sum(p[3] for p in sheet["csr_projects"]), 2)
    if spent < required:
        raise ValueError(f"CSR spending {spent} is below the required {required}")
    projects = [f"{name}. Under this {area} project in {where}, the Company spent ₹{amount:.2f} lakh, and {outcome}."
                for name, area, where, amount, outcome in sheet["csr_projects"]]
    return [para("Annual Report on Corporate Social Responsibility Activities", [
        "The Company's CSR policy focuses on agriculture, nutrition, education, water conservation, health and "
        "skills in the districts where our plants and farmer partners are located. All projects are carried out "
        "directly by the Company or through registered charitable trusts with at least three years of experience.",
        f"The average net profit of the Company for the three preceding financial years was ₹{sum(profits) / 3:.2f} "
        f"crore. The Company was required to spend ₹{required:.2f} lakh, being 2% of that amount. It spent "
        f"₹{spent:.2f} lakh on the projects below, of which ₹{spent - required:.2f} lakh was over and above the "
        "requirement and will not be set off against future years. There is no unspent amount.",
    ] + projects + CSR_MORE, page_break=True)]


PRINCIPLES = [
    ("Principle 1: Ethics, Transparency and Accountability", [
        "All Directors, senior managers and employees completed the annual training on the Code of Conduct, which "
        "now includes a module on fair dealing with farmers and distributors. No fines or penalties were imposed on "
        "the Company, its Directors or key managerial personnel by any regulator or court during the year.",
        "The Company has an anti-bribery policy that applies to all employees and to agents acting for the Company. "
        "No case of bribery or corruption was reported during the year."]),
    ("Principle 2: Safe and Sustainable Goods", [
        "All plants are certified to FSSC 22000. 41% of packaging by weight was recyclable mono-layer film, up from "
        "38% last year, and the Company collected 2,380 tonnes of plastic packaging through registered recyclers to "
        "meet its extended producer responsibility obligation in full.",
        "The Company's sourcing code requires suppliers to pay at least the minimum wage, to employ no children, "
        "and to follow the law on pesticide use. Twenty-eight major suppliers were assessed against the code."]),
    ("Principle 3: Well-being of Employees", [
        "All permanent employees are covered by health insurance, accident insurance and provident fund. Crèche "
        "facilities are available at the five largest plants. The return-to-work rate after parental leave was 97%.",
        "The lost-time injury frequency rate for the Company as a whole was 0.34 per million man-hours, against "
        "0.41 last year. There was no fatality at any plant or depot."]),
    ("Principle 4: Responsiveness to Stakeholders", [
        "The Company's key stakeholders are farmers, distributors, consumers, employees, shareholders and the "
        "communities around its plants. Each group is engaged through regular meetings, surveys and grievance "
        "channels, and the results are reviewed by the Board's Stakeholders' Relationship and CSR Committees."]),
    ("Principle 5: Human Rights", [
        "No child labour, forced labour or involuntary labour is used at any plant. Contract workers are paid at "
        "least the minimum wage, and payment through bank accounts is checked every month. All plants were assessed "
        "for human rights risks during the year, and no significant risk was found."]),
    ("Principle 6: Protecting the Environment", [
        "Specific energy use fell by 4.1% and specific water use by 5.6% compared with the previous year. Four plants "
        "now run with zero liquid discharge. Renewable sources met 12% of the Company's power need, and will meet "
        "more than one-fifth once the 4.2 MW solar plant at Indore is complete.",
        "The environmental performance of each plant during the year was as follows."]),
    ("Principle 7: Responsible Public Policy Advocacy", [
        "The Company is a member of two industry associations for edible oils and food processing. Its "
        "representations during the year were on edible oil import duty, packaging rules and the labelling of "
        "blended oils."]),
    ("Principle 8: Inclusive Growth", [
        "The farmer partnership programme reached 19,600 farmers. A social impact assessment of the soil-testing "
        "project found an average reduction of 12% in fertiliser use among participating farmers, with no loss of "
        "yield. Purchases from micro and small enterprises were 18% of all purchases of goods and services."]),
    ("Principle 9: Responsible Engagement with Consumers", [
        "Consumers can reach the Company through a toll-free number, e-mail and WhatsApp. 98.6% of consumer complaints "
        "were resolved within seven days. There were no product recalls and no cases of misleading advertising "
        "during the year. All packs carry nutrition information and allergen statements in English and Hindi."]),
]


def sustainability_report(sheet: dict, f: dict) -> list[dict]:
    rng = random.Random(23)
    plants = []
    for p in sheet["plants"]:
        plants.append(
            f"{p['name']}: {indian(rng.randint(9000, 46000))} MWh of electricity, of which {rng.uniform(0, 18):.1f}% "
            f"from renewable sources; {indian(rng.randint(18000, 210000))} kilolitres of water drawn, of which "
            f"{rng.uniform(10, 45):.1f}% was recycled; {rng.uniform(40, 900):.1f} tonnes of waste, of which "
            f"{rng.uniform(70, 99):.1f}% was recycled or reused; and {indian(rng.randint(4500, 60000))} tonnes of "
            "greenhouse gas emissions (Scope 1 and Scope 2)."
        )
    blocks = [para("Business Responsibility and Sustainability Report", [
        "This report describes the Company's performance on environmental, social and governance matters for "
        "FY 2025-26, in the format required by the listing regulations. It covers all twelve manufacturing plants, "
        "the eighteen depots and the head office.",
        "Our goals for 2030 are to meet 30% of our power need from renewable sources, to recycle at least 40% of "
        "the water we use, to send no process waste to landfill, and to bring 30,000 farmers into the farmer "
        "partnership programme. The Board's Risk Management Committee reviews progress against these goals twice "
        "a year.",
        "Management and process. The Managing Director is responsible for the Company's business responsibility "
        "policies, which cover all nine principles of the National Guidelines on Responsible Business Conduct. The "
        "policies are available on the Company's website and were reviewed by the Board in March 2026.",
    ], page_break=True)] + BRSR_GENERAL
    blocks.append(para("Section C: Principle-wise Performance", [
        "This section reports the Company's performance against each of the nine principles of the National "
        "Guidelines on Responsible Business Conduct."], page_break=True))
    for title, paragraphs in PRINCIPLES:
        more = PRINCIPLES_MORE.get(title.split(":")[0], [])
        blocks.append(para(title, paragraphs + more + (plants if title.startswith("Principle 6") else [])))
    return blocks


# --- AGM notice ---------------------------------------------------------------------------


def agm_notice(company: dict, sheet: dict, f: dict) -> list[dict]:
    agm = sheet["agm"]
    items = [
        "1. To receive, consider and adopt the audited financial statements of the Company for the financial year "
        "ended 31 March 2026, together with the reports of the Board of Directors and the Auditors.",
        f"2. To declare a final dividend of ₹{sheet['dividend_per_share']:.2f} per equity share for the financial "
        "year ended 31 March 2026.",
        "3. To appoint a Director in place of Mr. Vikram Singh Rathore (DIN 05529104), who retires by rotation and, "
        "being eligible, seeks re-appointment.",
        "4. To ratify the remuneration of the cost auditors for the financial year 2026-27.",
        "5. To re-appoint Mr. Rajendra Malviya (DIN 07381946) as Managing Director for a further term of five years "
        "from 1 October 2026.",
    ]
    return [
        para("Notice of the Annual General Meeting", [
            f"Notice is hereby given that the {sheet['report_number']} Annual General Meeting of the members of "
            f"{company['name']} will be held on {agm['date']} at {agm['time']} at {agm['venue']}, to transact the "
            "following business:"] + items + [
            "A member entitled to attend and vote at the meeting may appoint a proxy to attend and vote instead of "
            "himself or herself. The proxy form must reach the registered office at least 48 hours before the "
            "meeting.",
            f"The register of members will remain closed from {agm['book_closure']}, both days inclusive.",
            f"By order of the Board, {sheet['company_secretary']}, Company Secretary. Indore, {sheet['board_date']}.",
        ], page_break=True),
        {"page_break": True, "heading": "Explanatory Statement under Section 102 of the Companies Act, 2013", "paragraphs": agm_items_more(sheet, f) + [
            f"Item 4. The Board, on the recommendation of the Audit Committee, has appointed {sheet['cost_auditor']} "
            "as cost auditors for FY 2026-27 at a remuneration of ₹4.75 lakh plus taxes and out-of-pocket expenses. "
            "Under the Companies (Audit and Auditors) Rules, 2014, this remuneration must be ratified by the "
            "shareholders. None of the Directors is interested in this resolution.",
            "Item 5. Mr. Rajendra Malviya has been Managing Director since 2019, and the present term ends on 30 "
            "September 2026. Over these years revenue has grown from ₹2,104.60 crore in FY 2020-21 to "
            f"₹{money(f['fy26']['revenue'])} crore. On the recommendation of the Nomination and Remuneration Committee, "
            "the Board has re-appointed Mr. Malviya for a further term of five years from 1 October 2026, at a fixed salary "
            "of ₹2.95 crore a year with annual increases of up to 10%, and variable pay of up to 40% of the fixed "
            "salary linked to targets set by the Board. Except Mr. Malviya, none of the Directors is interested in "
            "this resolution, which is proposed as an ordinary resolution.",
        ]},
        para("Instructions for Voting", [
            "Remote e-voting. Members can vote electronically from 9:00 a.m. on 15 September 2026 to 5:00 p.m. on 17 "
            "September 2026. The cut-off date for deciding who may vote is 11 September 2026. A member who has voted "
            "electronically may attend the meeting but may not vote again.",
            "Voting at the meeting. Members who have not voted electronically may vote by ballot paper at the meeting.",
            "Scrutiniser. The Board has appointed Ms. Ritu Sanghvi, Practising Company Secretary, as scrutiniser, who "
            "will announce the results within two working days after the meeting, and they will be placed on the "
            "Company's website and sent to the stock exchange.",
            "Dividend. If approved, the dividend will be paid on or after 23 September 2026 to members whose names are "
            "on the register of members on 11 September 2026. Members are requested to update their bank details "
            "with their depository participant, or with the Registrar if they hold shares in physical form.",
        ]),
    ] + agm_more(sheet) + [
        para("Proxy Form (Form No. MGT-11)", [
            "Name of the member(s): ______________________. Registered address: ______________________. "
            "Folio No. or DP ID and Client ID: ______________________.",
            "I/We, being the member(s) of ______ shares of the above named company, hereby appoint "
            "______________________ as my/our proxy to attend and vote for me/us and on my/our behalf at the "
            f"{sheet['report_number']} Annual General Meeting of the Company to be held on {agm['date']}, and at any "
            "adjournment thereof, in respect of the resolutions set out in the notice.",
            "Signed this ____ day of ______ 2026. Signature of shareholder: ____________. Signature of proxy holder: "
            "____________.",
            "Note: This form must be deposited at the registered office of the Company not less than 48 hours before "
            "the start of the meeting.",
        ]),
    ]


# --- Longer sections added to reach the length of a real annual report -------------------------

QUARTER_STORY = {
    "oil": [
        "Soft imported oil prices helped volumes, and the one-litre pouch gained shelf space.",
        "The late monsoon slowed seed arrivals and raised mustard and soybean prices, so the plant ran at a lower load.",
        "Festive demand for edible oil before Diwali kept the plant at full load through October and November.",
        "Easier palm oil prices and steady demand kept output close to the plan.",
    ],
    "flour": [
        "Wheat from the new rabi crop was plentiful, and demand for atta was steady through the summer.",
        "Flooding in August disrupted dispatches for several days, and output dipped below the plan.",
        "Demand for besan, sooji and atta rose ahead of the festivals, and the plant ran extra shifts.",
        "Wheat prices stayed firm before the new crop, but sales of the larger packs kept the plant busy.",
    ],
    "spice": [
        "Summer is a lean season for spices, and the plant used the time for maintenance and training.",
        "Demand rose with Ganesh Chaturthi and Onam, and the new ready-to-cook mixes added volume from July.",
        "The festive season brought the plant's highest output of the year, including gift packs for Diwali.",
        "Output settled back to normal levels, with export orders filling part of the gap.",
    ],
}

PROJECTS = [
    "a new nitrogen-flushing system on the filling line, which extends the shelf life of packs",
    "an automatic sampling unit at the seed intake, so that every truck is tested the same way",
    "a second weighbridge, which cut the waiting time for farmers' trucks at the gate by about an hour",
    "a covered loading bay, so that dispatches are not delayed by rain",
    "a metal detector and checkweigher at the end of each packing line",
    "a rainwater harvesting system that recharges about 9,000 kilolitres a year",
    "an upgraded fire hydrant system, approved by the state fire service",
    "a new laboratory instrument for faster testing of moisture and oil content",
]

COMMUNITY = [
    "The plant's employees ran a blood donation camp in the town, and 212 units were collected.",
    "The plant supports the government primary school next to it with drinking water, toilets and a library.",
    "Doctors from the plant's health centre held eye check-up camps in four nearby villages.",
    "The plant gave a hundred trainees from the district an eight-week course in food plant operation.",
    "During the monsoon, the plant's team helped the local body clear drains on the industrial area roads.",
]

AUDITS = [
    "It received the state's award for safety in food processing units in the medium category.",
    "An audit by a large retail customer rated the plant 'A' for food safety and hygiene.",
    "The plant's ISO 50001 energy management certification was renewed for three years.",
    "A surprise inspection by the food safety authority found no deviation.",
]

DEPOT_EXTRA = [
    "The depot works two shifts in the festive months and one shift for the rest of the year.",
    "Distributors in the area collect about a third of their orders themselves, which saves freight.",
    "A new warehouse management system was introduced, and stock counts now match the books every week.",
    "The depot's team has twelve permanent staff and about thirty loaders employed through a contractor.",
    "Returns of damaged or expired stock are checked at the depot and sent back to the plant for disposal.",
]


def plant_type(plant: dict) -> str:
    product = plant["products"][0].lower()
    if "oil" in product or "vanaspati" in product:
        return "oil"
    if any(word in product for word in ("atta", "besan", "sooji", "maida")):
        return "flour"
    return "spice"


def plant_details(plant: dict, monthly: list[float], rng: random.Random) -> list[str]:
    """More of a plant's year: by quarter, its laboratory, projects, people around it."""
    kind = plant_type(plant)
    by_quarter = [sum(monthly[i * 3:(i + 1) * 3]) for i in range(4)]
    quarters = " ".join(
        f"In the {QUARTERS[i]} quarter the plant produced {indian(round(by_quarter[i]))} tonnes. {QUARTER_STORY[kind][i]}"
        for i in range(4)
    )
    if kind == "oil":
        lab = (f"Laboratory. Free fatty acid in the finished oil averaged {rng.uniform(0.05, 0.2):.2f}% and moisture "
               f"{rng.uniform(0.02, 0.08):.2f}%, both well within the limits of the food safety regulations. Every tanker "
               "of crude oil was tested for adulterants before it was unloaded.")
    elif kind == "flour":
        lab = (f"Laboratory. Moisture in the finished flour averaged {rng.uniform(11, 13):.1f}% and gluten "
               f"{rng.uniform(9, 11):.1f}%. Every lot of wheat was tested for moisture, foreign matter and pesticide "
               "residues before it was accepted.")
    else:
        lab = (f"Laboratory. Moisture in the finished spices averaged {rng.uniform(8, 10):.1f}% and the microbial count "
               f"stayed below {rng.randint(20, 60)} thousand cfu per gram. Every lot of whole spice was tested for "
               "colour, aflatoxin and pesticide residues before it was accepted.")
    first, second = rng.sample(PROJECTS, 2)
    return [
        f"Quarter by quarter. {quarters}",
        lab,
        f"Projects. During the year the plant installed {first}, at a cost of ₹{rng.uniform(8, 60):.1f} lakh, and "
        f"{second}, at a cost of ₹{rng.uniform(5, 40):.1f} lakh.",
        f"Customers. The plant supplied {rng.randint(4, 9)} of our depots and {rng.randint(40, 220)} distributors "
        f"directly. The average time from order to dispatch was {rng.uniform(14, 30):.0f} hours.",
        f"Community and recognition. {rng.choice(COMMUNITY)} {rng.choice(AUDITS)}",
    ]


STORIES = [
    ("A farmer producer organisation in Kota",
     "The Hadoti Sarson Producer Company was formed in 2018 by 420 mustard growers from three blocks of Kota "
     "district, and now has 1,350 members. It sold 6,800 tonnes of mustard seed to our Kota plant this year, cleaned "
     "and graded at its own warehouse. Because the seed arrives tested and in full truckloads, the Company pays the "
     "producer company a small premium over the mandi price, which is shared among the members. Its chief executive, "
     "Mahesh Meena, says the members now plan their sowing around the assured price announced each September."),
    ("A shopkeeper in Raipur",
     "Lakshmi Sahu runs a grocery shop in the Gudhiyari market in Raipur, which the Sahu family has run for two "
     "generations. Annapurna Chakki atta has been on its shelves since our Raipur mill opened in 2018. When the "
     "five-kilogram pack ran short during the floods in August, our salesperson arranged supplies from the Jabalpur "
     "mill within two days. Lakshmi now orders through a distributor's mobile application and pays by UPI, and says "
     "the shop can stock more of the ready-to-cook mixes because she no longer has to keep large stocks of atta."),
    ("A farmer in Ujjain district",
     "Ramesh Patidar grows soybean and wheat on eleven acres near Tarana. Ramesh joined our farmer partnership programme "
     "in 2021, when a soil test showed that the farm was using almost twice the phosphate the fields needed. This year Ramesh "
     "cut the fertiliser bill by about ₹14,000, and the soybean yield was the best in the village. When mustard and "
     "soybean prices swung in August, Ramesh says, the assured price announced before sowing made it possible to plan loan "
     "repayments without worry. The family now uses our SMS advice service to decide when to spray and when to harvest."),
    ("A distributor in Akola",
     "Sunanda Deshpande took over the family trading business in Akola in 2019 and became our distributor for "
     "western Vidarbha two years later. Sunanda's business serves 640 shops in four talukas with three vans. Ordering through our "
     "mobile application, Sunanda says, has cut the time spent on paperwork by half, and stock, "
     "outstanding payments and schemes now appear on one screen. In the festive season Sunanda's sales of gift packs were "
     "the highest of any distributor in Maharashtra."),
    ("An operator at Dewas",
     "Arjun Solanki joined our skill centre at Dewas in 2023 after leaving college, and now runs one of the roller "
     "mills on the new chakki-atta line. Arjun was part of the team that started the line in April 2025 and helped "
     "train the operators who joined later in the year. Arjun is studying for a diploma in food technology through a "
     "distance course paid for by the Company, with the aim of becoming a shift supervisor."),
    ("A teacher in Jabalpur",
     "Kavita Thakur teaches science at a government girls' school in Jabalpur district, where our scholarship "
     "programme supports students to finish Class 12. Of the 41 girls from the school who received scholarships "
     "over the last three years, 37 completed school and 12 joined college. Many of them, Kavita says, would have "
     "left school after Class 10 to help at home. One former student is now training as a nurse in Bhopal."),
    ("A quality manager at Malanpur",
     "Farah Qureshi heads quality at our spice blend plant at Malanpur. In October, as the plant ran extra shifts to "
     "make Diwali gift packs, the quality team tested every one of the 1.8 lakh packs' batches for weight, seal and labelling "
     "before dispatch. The plant had no consumer complaint about the gift packs. Farah also led the plant's move to "
     "a new label design that prints allergen information in larger type."),
    ("A depot team in Hoshangabad",
     "When the meteorological department issued a red alert for the Narmada valley on 18 August 2025, the five-member "
     "team at our Hoshangabad depot worked through the night to move stock to the upper floor. The next morning the "
     "river entered the lower part of the town. The depot was closed for nine days, but almost no finished goods "
     "were lost, and the team spent the following week helping our CSR partner distribute ration kits to families "
     "whose homes had been flooded."),
]

NEW_PRODUCTS = [
    ("Poha mix", "a ready-to-cook mix of flattened rice, peanuts and spices that cooks in five minutes"),
    ("Upma mix", "a roasted semolina mix with curry leaves and mustard seed, made at Ratlam"),
    ("Low-sodium garam masala", "a blend with a third less salt, developed for families watching their blood pressure"),
    ("Low-sodium chaat masala", "the second of our low-sodium blends, sold in a 50 g shaker pack"),
    ("Kachi ghani mustard oil, 200 ml", "a small bottle for first-time buyers in towns where loose oil still dominates"),
    ("Multigrain atta, 10 kg", "a family pack of our multigrain flour, launched for Maharashtra"),
    ("Besan, 2 kg", "a larger pack for families that cook snacks at home in the festive season"),
    ("Pav bhaji masala", "a blend for the Maharashtra market, where it sells mainly in modern trade"),
    ("Sambar masala", "a blend developed for the South Indian communities in our larger cities"),
    ("Festive gift pack, nine spices", "a box of nine spices in glass jars, sold through modern trade and e-commerce"),
    ("Refined soybean oil, 2 litre", "a pack size between the pouch and the jar, popular with small families"),
]

TOP_EMPLOYEES = [
    ("Vice President, Procurement", 2004), ("General Manager, Sales", 2008), ("Plant Head, Indore", 2006),
    ("Plant Head, Butibori", 2012), ("General Manager, Quality", 2010), ("Head, Human Resources", 2015),
    ("Head, Information Technology", 2018), ("General Manager, Exports", 2013), ("Plant Head, Kota", 2016),
    ("Head, Supply Chain", 2011),
]
FIRST_NAMES = ["Amit", "Sanjay", "Priya", "Rohit", "Deepa", "Manoj", "Swati", "Arvind", "Kiran", "Nitin"]
LAST_NAMES = ["Sharma", "Joshi", "Verma", "Dubey", "Tiwari", "Pawar", "Choudhary", "Saxena", "Kulkarni", "Mishra"]


def stories() -> list[dict]:
    return [para("Stories from the Year", [
        "Behind every figure in this report are people: the farmers who grow our raw materials, the distributors "
        "and shopkeepers who sell our products, our employees, and the communities we work with. Here are six of "
        "their stories from the year."], page_break=True)] + [para(title, [text]) for title, text in STORIES]


def product_development() -> list[dict]:
    return [para("Product Development", [
        "The product development laboratory at Indore launched eleven new products during the year. Each was tested "
        "with consumers in at least two cities before launch, and each has a shelf life of at least nine months."]
        + [f"{name}: {description}." for name, description in NEW_PRODUCTS])]


def employees_annexure() -> list[dict]:
    rng = random.Random(37)
    people = []
    for role, joined in TOP_EMPLOYEES:
        people.append((rng.uniform(42, 138), f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}", role, joined,
                       rng.randint(36, 58), rng.choice(["B.Tech.", "M.B.A.", "B.Sc., M.B.A.", "C.A.", "M.Sc."])))
    people.sort(reverse=True)
    lines = [f"{name}, {role}, {qualification}, aged {age}, with the Company since {joined}: remuneration of "
             f"₹{pay:.2f} lakh." for pay, name, role, joined, age, qualification in people]
    return [para("Annexure B to the Board's Report: Particulars of Employees", [
        "The ten employees with the highest remuneration during the year are listed below. All are in permanent "
        "employment, none holds 2% or more of the Company's shares, and none is a relative of any Director."] + lines
        + ["No employee who worked for only part of the year received remuneration at a rate of ₹8.50 lakh a month "
           "or more."], page_break=True)]


COMMITTEE_MEETINGS = {
    "Audit Committee": [
        ("22 May 2025", "reviewed the audited financial statements for FY 2024-25 and the auditor's report"),
        ("7 August 2025", "reviewed the results for the first quarter and the internal audit of the Indore and Dewas plants"),
        ("6 November 2025", "reviewed the results for the second quarter and the inventory write-down"),
        ("5 February 2026", "reviewed the results for the third quarter and approved the internal audit plan for FY 2026-27"),
        ("19 March 2026", "met the statutory auditors without management present and reviewed related party transactions"),
    ],
    "Risk Management Committee": [
        ("3 June 2025", "reviewed the risk register and the monsoon outlook"),
        ("10 September 2025", "reviewed the impact of the late monsoon and the floods, and asked for fortnightly reports on forward cover"),
        ("4 December 2025", "reviewed the cyber security audit and the plan for the Akola spices plant"),
        ("5 March 2026", "reviewed the risk register and the climate risks to the farmer partnership programme"),
    ],
}


def governance_extras(sheet: dict) -> list[dict]:
    rng = random.Random(101)
    skills = ["agriculture and commodities", "food technology and safety", "finance and audit",
              "sales and distribution", "technology", "governance"]
    matrix = [f"{d['name']}: " + ", ".join(rng.sample(skills, rng.randint(2, 4))) + "."
              for d in sheet["directors"]]
    meetings = []
    for committee, items in COMMITTEE_MEETINGS.items():
        meetings.append(f"{committee}. " + " ".join(f"On {date}, the Committee {business}." for date, business in items))
    return [
        para("Skills of the Board", [
            "The Board has identified six skills it needs to guide the Company. The skills of each Director, as "
            "assessed by the Nomination and Remuneration Committee, are listed below."] + matrix),
        para("Business of the Main Committees", [
            "The main business taken up at the meetings of the Audit Committee and the Risk Management Committee "
            "during the year is summarised below."] + meetings),
    ]


def governance_certificates(company: dict, sheet: dict) -> list[dict]:
    return [
        para("Declaration on the Code of Conduct", [
            "I confirm that all members of the Board and senior management have affirmed compliance with the "
            "Company's Code of Conduct for the financial year ended 31 March 2026.",
            f"{company['managing_director']}, Managing Director. Indore, {sheet['board_date']}.",
        ], page_break=True),
        para("Certificate of the Managing Director and the Chief Financial Officer", [
            "We have reviewed the financial statements and the cash flow statement for the year ended 31 March 2026 "
            "and, to the best of our knowledge and belief, these statements do not contain any materially untrue "
            "statement or omit any material fact, and together present a true and fair view of the Company's "
            "affairs in compliance with the accounting standards and the law.",
            "No transaction entered into by the Company during the year was fraudulent, illegal or in violation of "
            "the Company's Code of Conduct. We accept responsibility for establishing and maintaining internal "
            "controls for financial reporting, have evaluated their effectiveness, and have disclosed to the "
            "auditors and the Audit Committee that we found no deficiency in their design or operation.",
            "We have told the auditors and the Audit Committee that there were no significant changes in internal "
            "control over financial reporting or in accounting policies during the year, and no instance of "
            "significant fraud of which we became aware.",
            f"{company['managing_director']}, Managing Director, and {company['cfo']}, Chief Financial Officer.",
        ]),
        para("Certificate on Corporate Governance", [
            f"To the Members of {company['name']}. We have examined the compliance with the conditions of corporate "
            "governance by the Company for the year ended 31 March 2026, as laid down in the listing regulations. "
            "Compliance is the responsibility of management. Our examination was limited to the procedures adopted "
            "by the Company to ensure compliance, and is neither an audit nor an expression of opinion on the "
            "financial statements.",
            "In our opinion, and to the best of our information and the explanations given to us, the Company has "
            "complied with the conditions of corporate governance laid down in the listing regulations.",
            "We further certify that none of the Directors on the Board of the Company has been debarred or "
            "disqualified from being appointed or continuing as a director of a company by the Securities and "
            "Exchange Board of India, the Ministry of Corporate Affairs or any other statutory authority.",
            f"For {sheet['secretarial_auditor']}. Ritu Sanghvi, Partner. Indore, 8 May 2026.",
        ]),
    ]


def shareholder_extras(sheet: dict) -> list[dict]:
    unclaimed = [("2018-19", "20 September 2019", 1.42, "26 October 2026"), ("2019-20", "18 September 2020", 0.96, "24 October 2027"),
                 ("2020-21", "24 September 2021", 1.05, "30 October 2028"), ("2021-22", "23 September 2022", 0.88, "29 October 2029"),
                 ("2022-23", "22 September 2023", 0.79, "28 October 2030"), ("2023-24", "20 September 2024", 0.82, "26 October 2031"),
                 ("2024-25", "19 September 2025", 0.86, "25 October 2032")]
    lines = [f"Dividend for FY {fy}, declared on {declared}: ₹{amount:.2f} lakh unclaimed, last date to claim {last}."
             for fy, declared, amount, last in unclaimed]
    plants = [f"{p['name']}: {p['location']}." for p in sheet["plants"]]
    return [
        para("Unclaimed Dividends", [
            "Shareholders who have not claimed their dividends for the years below should write to the Registrar, "
            "quoting their folio number or DP ID and Client ID, before the last date shown."] + lines),
        para("Plant Locations", plants),
        para("Financial Calendar for FY 2026-27", [
            "Results for the quarter ending 30 June 2026: by 14 August 2026. Results for the quarter ending 30 "
            "September 2026: by 14 November 2026. Results for the quarter ending 31 December 2026: by 14 February "
            "2027. Audited results for the year ending 31 March 2027: by 30 May 2027. Annual General Meeting for "
            "FY 2026-27: by 30 September 2027.",
        ]),
        para("Address for Correspondence", [
            "Shareholders may write to the Registrar, Malwa Registry Services Private Limited, 7 Race Course Road, "
            f"Indore 452003, or to the Company Secretary, {sheet['company_secretary']}, at the registered office. "
            "Complaints may also be lodged on the stock exchange's and the Securities and Exchange Board of India's "
            "online complaint systems.",
        ]),
    ]


def extra_notes(company: dict, sheet: dict, f: dict, start: int) -> list[dict]:
    fy26, fy25 = f["fy26"], f["fy25"]
    liab = f["liabilities"]
    current_assets = sum(f["inventory"]) + sum(f["receivables"]) + f["cash"] + f["other_ca"]
    current_liabilities = f["short_term"] + liab["Trade payables"] + liab["Other current liabilities"] + liab["Current provisions"]
    debt = sum(f["long_term"]) + f["short_term"]
    ratios = [
        f"Current ratio: {current_assets / current_liabilities:.2f} (last year 1.41).",
        f"Debt-equity ratio: {debt / f['net_worth']:.2f} (last year 0.30), lower because of loan repayments.",
        f"Debt service coverage ratio: {(fy26['pat'] + fy26['depreciation'] + fy26['finance']) / (fy26['finance'] + f['repaid']):.2f} "
        "(last year 3.12), higher because of higher profit.",
        f"Return on equity: {fy26['pat'] / f['net_worth'] * 100:.2f}% (last year {fy25['pat'] / f['net_worth_fy25'] * 100:.2f}%).",
        f"Inventory turnover ratio: {fy26['materials'] / sum(f['inventory']):.2f} (last year 5.08).",
        f"Trade receivables turnover ratio: {fy26['revenue'] / sum(f['receivables']):.2f} (last year 13.95).",
        f"Trade payables turnover ratio: {fy26['materials'] / liab['Trade payables']:.2f} (last year 10.06).",
        f"Net profit ratio: {fy26['pat'] / fy26['revenue'] * 100:.2f}% (last year {fy25['pat'] / fy25['revenue'] * 100:.2f}%).",
        f"Return on capital employed: {(fy26['pbt'] + fy26['finance']) / (f['net_worth'] + debt) * 100:.2f}% (last year 16.20%).",
    ]
    items = [
        ("Financial Ratios", ["The ratios required by Schedule III to the Companies Act, 2013 are given below. No ratio "
                              "changed by more than 25% except the debt-equity ratio, for the reason stated."] + ratios),
        ("Capital Management", [
            "The Company manages its capital to keep a debt-equity ratio below 0.75 and to fund growth mainly from "
            "internal accruals. The Board reviews the capital structure every year. The Company has complied with all "
            "the financial covenants of its loan agreements."]),
        ("Fair Value Measurement", [
            "Investments in debt mutual funds are measured at fair value using the net asset values published by the "
            "fund houses, which are level 1 inputs. The carrying amounts of trade receivables, cash, trade payables "
            "and borrowings are a reasonable approximation of their fair values."]),
        ("Dues to Micro and Small Enterprises", [
            "Dues to micro and small enterprises have been identified on the basis of information collected by the "
            "Company. The principal amount due at the year end was ₹44.10 crore, none of which was overdue. No "
            "interest was paid or payable under the Micro, Small and Medium Enterprises Development Act, 2006."]),
        ("Corporate Social Responsibility Expenditure", [
            "The amount spent on CSR activities during the year is described in the annual report on CSR activities. "
            "No amount was spent on the construction or acquisition of any asset, and nothing was paid to a related "
            "party for CSR activities."]),
        ("Additional Disclosures under Schedule III", [
            "The Company does not hold any benami property, and no proceeding is pending against it under the Benami "
            "Transactions (Prohibition) Act, 1988. It has not been declared a wilful defaulter by any bank or "
            "financial institution.",
            "The Company has no transactions with companies struck off under the Companies Act, 2013. It has not "
            "traded or invested in crypto currency or virtual currency, and has not advanced or received funds to or "
            "from any other person with the understanding that they would be lent or invested on its behalf.",
            "The Company has not revalued its property, plant and equipment or intangible assets during the year. "
            "There is no charge or satisfaction yet to be registered with the Registrar of Companies beyond the "
            "statutory period.",
        ]),
        ("Research and Development Expenditure", [
            "Expenditure on research and development was ₹2.84 crore, all of it revenue expenditure charged to profit "
            "and loss, mainly for the salaries of the product development team, consumer testing of new products and "
            "the joint project on mustard varieties with an agricultural university. No research expenditure was "
            "capitalised."]),
        ("Imports and Foreign Currency", [
            "The value of imports on a cost, insurance and freight basis was ₹598.60 crore for raw materials, mainly "
            "crude palm oil and crude soybean oil, ₹9.85 crore for spare parts and ₹3.90 crore for capital goods. "
            "Expenditure in foreign currency on travel, testing and subscriptions was ₹0.62 crore. Earnings in foreign "
            "currency from exports, on a free on board basis, were ₹101.25 crore.",
            "Foreign currency exposures not hedged at the year end were payables of US$ 3.1 million and receivables of "
            "US$ 1.6 million. Forward contracts outstanding at the year end, all for imports and exports, were US$ "
            "2.4 million."]),
        ("Contract Balances", [
            "Contract liabilities, being advances received from distributors and institutional customers for goods "
            "not yet delivered, were ₹34.85 crore at the year end, against ₹31.60 crore a year earlier. All of last "
            "year's contract liabilities were recognised as revenue during the year. The Company has no contract "
            "assets, as it does not deliver goods before it has the right to bill for them."]),
        ("Loans, Guarantees and Investments", [
            "The Company has not given any loan or guarantee, or provided any security, to any person or body "
            "corporate, other than loans to its own employees under its staff loan schemes. Its only investments are "
            "the units of debt mutual funds described in Note 6, made within the limits of Section 186 of the Act."]),
        ("Maturity of Lease Liabilities", [
            "Lease liabilities at the year end were ₹14.65 crore, of which ₹5.20 crore is payable within one year, "
            "₹7.85 crore between one and five years and ₹1.60 crore after five years. Interest on lease liabilities of "
            "₹1.10 crore is included in finance costs, and depreciation on right-of-use assets of ₹4.35 crore is "
            "included in depreciation. Total cash paid for leases during the year was ₹6.05 crore."]),
        ("Government Grants", [
            "The Company received a capital subsidy of ₹1.85 crore under the state government's scheme for food "
            "processing units, for the ready-to-cook mix line at Ratlam, and an incentive of ₹0.42 crore under the "
            "scheme for rooftop solar plants at industrial units, for the Raipur plant. Both have been deducted from "
            "the cost of the assets concerned. The Company has met all the conditions attached to them."]),
        ("Movement in Provisions and Allowances", [
            "The allowance for expected credit losses was ₹1.20 crore at the start of the year. ₹0.53 crore was added "
            "during the year and ₹0.38 crore was used to write off debts that could not be recovered, leaving ₹1.35 "
            "crore at the year end.",
            "The provision for the expected cost of product returns and damaged stock at depots was ₹2.40 crore at the "
            "start of the year. ₹3.15 crore was added and ₹2.95 crore was used, leaving ₹2.60 crore at the year end. "
            "It is included in other current liabilities and is expected to be used within one year.",
            "The provision for the Company's obligation to collect plastic packaging under the extended producer "
            "responsibility rules was ₹0.85 crore at the start of the year, and ₹0.92 crore at the end, after "
            "payments of ₹1.48 crore to registered recyclers during the year."]),
        ("Critical Accounting Judgements", [
            "In applying its accounting policies, management made three judgements that have a significant effect on "
            "the financial statements. First, the demands from the tax authorities described in Note 27 have been "
            "treated as contingent liabilities, and not provided for, because management, on legal advice, does not "
            "expect them to result in an outflow. Second, plant and machinery is depreciated over twenty years, "
            "longer than the life in Schedule II, based on a technical assessment of how the Company's plants have "
            "lasted in practice. Third, the land at Akola has been classified as freehold land in property, plant and "
            "equipment, not as capital work in progress, because it is ready for its intended use as a building site."]),
        ("Exceptional Items", [
            "There were no exceptional items during the year or the previous year. The inventory write-down of ₹3.10 "
            "crore in the second quarter is part of the normal course of business and is included in the cost of "
            "materials consumed."]),
        ("Approval of the Financial Statements", [
            f"The financial statements were approved for issue by the Board of Directors on {sheet['board_date']}. "
            "Figures for the previous year have been regrouped where necessary to match the current year's "
            "classification."]),
    ]
    return [para(f"Note {number}: {title}", paragraphs) for number, (title, paragraphs) in enumerate(items, start=start)]


def brsr_plants(sheet: dict) -> list[dict]:
    rng = random.Random(29)
    workforce, safety = [], []
    for p in sheet["plants"]:
        men, women = rng.randint(80, 380), rng.randint(8, 90)
        workforce.append(
            f"{p['name']}: {men} men and {women} women in permanent employment, and {rng.randint(30, 300)} contract "
            f"workers. Employee turnover was {rng.uniform(4, 15):.1f}%, and {rng.uniform(78, 100):.1f}% of employees "
            f"received at least one training course during the year.")
        safety.append(
            f"{p['name']}: {rng.randint(0, 3)} lost-time injuries, {rng.randint(4, 40)} first-aid cases and "
            f"{rng.randint(60, 400)} near-miss reports. Every near miss was investigated, and {rng.randint(85, 100)}% of "
            "the actions agreed were completed within the year.")
    return [
        para("Workforce by Plant", [
            "The workforce at each plant at the end of the year was as follows."] + workforce),
        para("Health and Safety by Plant", [
            "Safety performance at each plant during the year was as follows. A near-miss report is an event that "
            "could have caused an injury but did not; we encourage reporting them so that we can act before an "
            "injury happens."] + safety),
    ]


def reappointment_details(sheet: dict) -> list[dict]:
    wanted = {"Vikram Singh Rathore", "Rajendra Malviya"}
    rows = [f"{d['name']} (DIN {d['din']}). {d['profile']} Director since {d['joined']}. Shares held in the Company: "
            f"{indian(d['shares'])}. Not related to any other Director."
            for d in sheet["directors"] if d["name"] in wanted]
    return [para("Details of Directors Seeking Re-appointment", [
        "The following information is given as required by the listing regulations and the secretarial standard on "
        "general meetings."] + rows)]


E_VOTING = [
    "Step 1. Log in to the e-voting system of the depository with which your shares are held, using your user ID "
    "and password. Members who hold shares in electronic form may also log in through their depository "
    "participant's website or mobile application, using the single sign-on facility.",
    "Step 2. After logging in, select the electronic voting event number of Vindhya Agro Foods Limited, which is "
    "given in the e-mail sent with this notice.",
    "Step 3. Cast your vote by selecting 'For' or 'Against' against each resolution, and confirm when prompted. "
    "Once you have confirmed your vote on a resolution, you cannot change it.",
    "Members who hold shares in physical form, or who have not registered their e-mail address, may obtain a user "
    "ID and password by writing to the Registrar with a scanned copy of their share certificate and a self-attested "
    "copy of their PAN card.",
    "Members who face any difficulty may call the depository's helpline, or write to the Company Secretary at the "
    "registered office. Corporate members must send a certified copy of the board resolution authorising their "
    "representative to vote, by e-mail to the scrutiniser.",
]


GLOSSARY = [
    "EBITDA: earnings before interest, tax, depreciation and amortisation.",
    "EPS: earnings per share, the profit for the year divided by the number of equity shares.",
    "FSSC 22000: a food safety management certification scheme recognised worldwide.",
    "Kachi ghani: mustard oil extracted by cold pressing, without heat.",
    "Chakki atta: whole wheat flour ground in a stone mill.",
    "LTIFR: lost-time injury frequency rate, the number of injuries that cause lost work time per million man-hours.",
    "MRP: the maximum retail price printed on a pack.",
    "Scope 1 and Scope 2 emissions: greenhouse gases from our own use of fuel, and from the electricity we buy.",
    "Zero liquid discharge: a plant that treats and reuses all its waste water and releases none outside.",
    "Ind AS: the Indian Accounting Standards notified under the Companies Act, 2013.",
    "CARO: the Companies (Auditor's Report) Order, 2020.",
    "BRSR: the Business Responsibility and Sustainability Report required by the listing regulations.",
    "Farmer producer organisation: a company or co-operative owned by farmers, which buys inputs and sells crops for its members.",
    "Mandi: a regulated agricultural market where farmers sell their crops by auction.",
]


def glossary() -> list[dict]:
    return [para("Glossary", GLOSSARY, page_break=True)]


# --- Further statutory disclosures -------------------------------------------------------------


def md_and_a_more() -> list[dict]:
    return [
        para("Exports", [
            "Exports were ₹104.60 crore, about 3.3% of revenue. Spices and spice blends went mainly to importers "
            "serving Indian communities in the United Arab Emirates, Oman and Qatar, and soybean meal from Sagar went "
            "to feed makers in Vietnam and Bangladesh. The steam sterilisation unit at Ujjain allowed us to meet the "
            "microbial limits of our Gulf customers without sending spices to an outside sterilisation plant, which "
            "saved about ten days on each shipment.",
            "Export sales are priced in US dollars. The Company sells forward part of its expected export receipts "
            "for up to three months, and at the year end had forward contracts of US$ 2.4 million outstanding.",
        ]),
        para("Logistics", [
            "Freight is our second largest cost after raw materials, at about 2% of revenue. Finished goods move from "
            "plants to depots in full truckloads hired through three transport contractors under annual rate "
            "contracts, and from depots to distributors in smaller vehicles. During the year we moved 11% of our "
            "long-distance volume by rail, using container trains from Indore and Nagpur, which is cheaper and "
            "produces less carbon dioxide per tonne than road transport.",
            "Each truck now carries an electronic seal and a GPS tracker. Distributors can follow their order on the "
            "ordering application, and the average time from dispatch at a depot to delivery fell to 19 hours.",
        ]),
        para("Sales and Marketing", [
            "Our sales team of 412 people covers distributors, wholesalers and the larger retailers in every district "
            "we serve. Each salesperson visits a fixed list of shops on a fixed day of the week, takes orders on a "
            "handheld device, and checks that our products are on display and within their shelf life.",
            "Our advertising is local and practical: wall paintings and shop boards in small towns, radio "
            "advertisements in Hindi and Marathi during the festive season, cooking demonstrations at weekly markets, "
            "and recipe videos on social media for the ready-to-cook mixes. We sponsored the cooking segment of a "
            "regional television channel's morning programme for six months.",
            "Modern trade and e-commerce together made up about 9% of sales, up from 7% last year. Quick-commerce "
            "platforms in the larger cities were the fastest growing channel, especially for spice blends and gift packs.",
        ]),
    ]


def governance_disclosures(sheet: dict) -> list[dict]:
    return [
        para("Further Disclosures", [
            "Commodity price risk and hedging. The Company's main commodity exposures are to soybean, mustard seed, "
            "crude palm oil, crude soybean oil and wheat. During the year it bought about 1.9 lakh tonnes of oilseed "
            "and 3.1 lakh tonnes of wheat. The Company does not trade in commodity derivatives; it manages price risk "
            "through forward purchases of physical stock for up to sixty days of need, and by changing selling prices "
            "every week. The policy is approved by the Board and reviewed by the Risk Management Committee.",
            "Fees to the statutory auditors. The total fees paid to the statutory auditors for all services during the "
            "year were ₹0.62 crore, of which ₹0.48 crore was for the statutory audit, ₹0.09 crore for the limited "
            "reviews of quarterly results and ₹0.05 crore for certification work.",
            "Credit ratings. The Company's long-term bank facilities are rated A+ with a stable outlook and its "
            "short-term facilities A1+. There was no change in the ratings during the year.",
            "Dematerialisation and share transfers. 99.2% of the shares are held in electronic form with the two "
            "depositories. Shares held in physical form can be transferred only after they are converted to electronic "
            "form, and requests for transmission or change of name are processed by the Registrar within thirty days.",
            "Outstanding convertible instruments. The Company has no outstanding warrants, convertible bonds or other "
            "instruments that could be converted into equity shares.",
            "Loans to firms in which Directors are interested. The Company has not given any loan or advance to any "
            "firm or company in which a Director is interested.",
            "Non-mandatory requirements. The Company has separate persons as Chairman and Managing Director, the "
            "Chairman is an independent Director, the auditors' opinion is unmodified, and the internal auditors "
            "report directly to the Audit Committee.",
        ]),
    ]


def remuneration_ratios(sheet: dict) -> list[dict]:
    rng = random.Random(43)
    lines = []
    for d in sheet["directors"]:
        ratio = rng.uniform(40, 62) if "Managing" in d["category"] else (
            rng.uniform(30, 42) if "Whole-time" in d["category"] else rng.uniform(1.8, 3.4))
        lines.append(f"{d['name']}: {ratio:.1f} times the median remuneration of employees; increase in remuneration "
                     f"during the year {rng.uniform(0, 11):.1f}%.")
    return [para("Ratio of Remuneration of Each Director to the Median Remuneration", [
        "The ratio of each Director's remuneration to the median remuneration of employees, and the percentage "
        "increase in each Director's remuneration during the year, as required by Section 197(12) of the Act, are "
        "given below. The remuneration of non-executive Directors consists of sitting fees and commission."] + lines
        + [f"The Company Secretary, {sheet['company_secretary']}, received an increase of 9.5% during the year."])]


def auditors_more() -> list[dict]:
    return [
        para("Information Other than the Financial Statements", [
            "The Board of Directors is responsible for the other information, which comprises the information included "
            "in the annual report but does not include the financial statements and our auditor's report on them. Our "
            "opinion on the financial statements does not cover the other information, and we do not express any form "
            "of assurance conclusion on it. In connection with our audit, our responsibility is to read the other "
            "information and consider whether it is materially inconsistent with the financial statements or our "
            "knowledge obtained in the audit. We have nothing to report in this regard.",
        ]),
        para("Further Auditor's Responsibilities", [
            "As part of an audit in accordance with the Standards on Auditing, we exercise professional judgement and "
            "maintain professional scepticism throughout the audit. We identify and assess the risks of material "
            "misstatement, whether due to fraud or error, design and perform audit procedures responsive to those "
            "risks, and obtain audit evidence that is sufficient and appropriate to provide a basis for our opinion.",
            "We obtain an understanding of internal financial controls relevant to the audit, evaluate the "
            "appropriateness of the accounting policies used and the reasonableness of accounting estimates, and "
            "conclude on the appropriateness of management's use of the going concern basis of accounting.",
            "We communicate with those charged with governance regarding the planned scope and timing of the audit and "
            "significant audit findings, and we provide them with a statement that we have complied with relevant "
            "ethical requirements regarding independence.",
        ]),
        para("Report on Other Legal and Regulatory Requirements", [
            "As required by Section 143(3) of the Act, we report that: (a) we have sought and obtained all the "
            "information and explanations which to the best of our knowledge and belief were necessary for the "
            "purposes of our audit; (b) in our opinion, proper books of account as required by law have been kept by "
            "the Company; (c) the balance sheet, the statement of profit and loss, the statement of changes in equity "
            "and the statement of cash flows agree with the books of account; (d) the financial statements comply with "
            "the Indian Accounting Standards; and (e) none of the Directors is disqualified from being appointed as a "
            "director under Section 164(2) of the Act.",
            "In our opinion, the remuneration paid by the Company to its Directors during the year is in accordance "
            "with the provisions of Section 197 of the Act.",
            "The Company has disclosed the impact of pending litigations on its financial position in its financial "
            "statements. It did not have any long-term contracts, including derivative contracts, for which there were "
            "any material foreseeable losses. There has been no delay in transferring amounts required to be "
            "transferred to the Investor Education and Protection Fund.",
            "The dividend paid by the Company during the year is in compliance with Section 123 of the Act. The "
            "Company's accounting software has an audit trail feature that was operating throughout the year for all "
            "relevant transactions, and the audit trail has been preserved as required by law.",
        ]),
    ]


MORE_POLICIES = [
    "Impairment of assets. At each balance sheet date the Company checks whether there is any sign that an asset "
    "may be impaired. If there is, the recoverable amount is estimated, and any shortfall below the carrying amount "
    "is charged to profit and loss.",
    "Borrowing costs. Borrowing costs that relate directly to building a qualifying asset are added to the cost of "
    "that asset until it is ready for use. Other borrowing costs are charged to profit and loss as they arise.",
    "Government grants. Grants are recognised when there is reasonable assurance that they will be received and "
    "that the Company will meet their conditions. Grants for assets are deducted from the cost of the asset.",
    "Dividends. A dividend is recognised as a liability only when it is approved by the shareholders.",
    "Earnings per share. Basic earnings per share is the profit for the year divided by the weighted average number "
    "of equity shares outstanding during the year. The Company has no instruments that could dilute it.",
    "Cash flow statement. Cash flows are reported using the indirect method, under which profit before tax is "
    "adjusted for non-cash items, changes in working capital and items that belong to investing or financing.",
]


BRSR_GENERAL = [
    para("Section A: General Disclosures", [
        "Details of the listed entity. Vindhya Agro Foods Limited, CIN L15142MP2003PLC015931, incorporated in 2003, "
        "with its registered office at Indore. The paid-up capital is ₹48.21 crore. This report is made on a "
        "standalone basis and covers the financial year 2025-26.",
        "Products and services. The Company makes edible oils (56% of revenue), packaged flour (30%), and spices and "
        "ready mixes (14%). Its products are sold in seven states of India and exported to five countries.",
        "Operations. The Company has twelve plants in Madhya Pradesh, Maharashtra, Rajasthan and Chhattisgarh, "
        "eighteen depots and a head office at Indore. It serves about 1.8 lakh retail outlets through its "
        "distributors.",
        "Employees. At the end of the year the Company had 3,486 permanent employees, of whom 15% were women, and "
        "about 2,700 contract workers. Two of the nine Directors on the Board are executive Directors and four of "
        "the Directors are women. The turnover rate for permanent employees was 8.9%.",
        "Holding, subsidiary and associate companies. The Company has none.",
        "Corporate social responsibility. CSR is applicable to the Company. Its turnover was "
        "₹3,195.25 crore and its net worth more than ₹1,000 crore. The CSR spending for the year is given in the "
        "annual report on CSR activities.",
        "Transparency. The Company has grievance channels for every group of stakeholders. During the year it "
        "received 438 complaints from consumers, 91 from distributors and retailers, 27 from shareholders, 21 from "
        "employees and workers, and 5 from communities near its plants. All but nine were resolved by the year end.",
    ]),
    {"page_break": True, "heading": "Section B: Management and Process Disclosures", "paragraphs": [
        "Policies. The Company has a board-approved policy for each of the nine principles of the National "
        "Guidelines on Responsible Business Conduct. The policies apply to the Company's own operations and, through "
        "the sourcing code, to its main suppliers. They are published on the Company's website.",
        "Commitments and goals. The Company's sustainability goals for 2030 are given at the start of this report. "
        "Progress against them is measured every quarter and reviewed by the Risk Management Committee twice a year.",
        "Oversight. The Managing Director is responsible for implementing the policies, and the Risk Management "
        "Committee of the Board oversees them. An independent assessment of the Company's practices against the "
        "policies was carried out by an external agency in January 2026, and its recommendations are being acted on.",
        "Statement by the Managing Director. This year we faced a late monsoon and floods, and we learned how closely "
        "our business depends on the climate and on the farmers we buy from. Our goals for water, energy and the "
        "farmer partnership programme are the right ones, and we will report on them openly every year.",
    ]},
]

LEADERSHIP = [
    {"page_break": True, "heading": "Section C: Leadership Indicators", "paragraphs": [
        "Life cycle assessments. The Company completed a life cycle assessment of its one-litre soybean oil pouch "
        "during the year. The largest share of the pouch's carbon footprint came from growing the soybean, followed "
        "by refining and transport; packaging was about 4% of the total. The results are being used to set goals "
        "with partner farmers for lower fertiliser and diesel use.",
        "Value chain partners. The Company assessed 28 major suppliers and 40 of its largest distributors for "
        "health and safety, working conditions and business ethics. No serious issue was found. Two transport "
        "contractors were asked to improve the rest periods given to their drivers, and both have done so.",
        "Biodiversity. None of the Company's plants is in or next to a protected area. The Akola site, bought during "
        "the year, was surveyed before purchase, and the old trees along its boundary will be kept.",
        "Training of the Board. All Directors attended a session on climate risk and its effect on agriculture in "
        "central India, given by a scientist from an agricultural university, in November 2025.",
        "Consumer awareness. The Company ran a campaign in Hindi and Marathi on reading food labels, which reached "
        "about 2.6 lakh people through cooking demonstrations, radio and social media.",
    ]},
]


AGM_NOTES = [
    "Proxies. A proxy may act for up to fifty members holding in total not more than 10% of the share capital of "
    "the Company. A proxy cannot speak at the meeting and can vote only on a poll.",
    "Questions. Members who wish to ask a question about the accounts or the business of the meeting are requested "
    "to write to the Company Secretary at least seven days before the meeting, so that the answer can be ready.",
    "Inspection of documents. The register of Directors and their shareholding, the register of contracts in which "
    "Directors are interested, and all documents referred to in this notice will be available for inspection at the "
    "registered office on all working days between 11:00 a.m. and 1:00 p.m. until the date of the meeting.",
    "Tax on dividend. Dividends are taxable in the hands of shareholders, and the Company will deduct tax at source "
    "at the rates prescribed by the Income-tax Act, 1961. Shareholders who are not liable to pay tax may submit Form "
    "15G or 15H to the Registrar by 11 September 2026 to receive their dividend without deduction.",
    "Nomination. Shareholders holding shares in physical form may nominate a person to whom their shares will pass "
    "in the event of death, by submitting Form SH-13 to the Registrar. Shareholders holding shares in electronic "
    "form should contact their depository participant.",
    "Updating details. Shareholders are requested to keep their address, e-mail address, bank account and PAN "
    "updated with their depository participant or the Registrar. Dividends of shareholders whose bank details are "
    "not registered cannot be paid electronically and will be held until the details are received.",
    "Electronic copies. In line with the circulars of the Ministry of Corporate Affairs, the annual report is being "
    "sent by e-mail to shareholders whose e-mail addresses are registered. Shareholders who would like a printed copy "
    "may ask the Company Secretary for one, free of charge.",
]


def agm_more(sheet: dict) -> list[dict]:
    return reappointment_details(sheet) + [
        para("Steps for Remote E-voting", E_VOTING),
        para("Notes to the Notice", AGM_NOTES),
    ]


# --- Detail for the notes, the segments and the later sections ------------------------------


def ppe_by_plant(sheet: dict, f: dict) -> list[str]:
    """The net block split across the plants, roughly in proportion to capacity and age."""
    plants = sheet["plants"]
    weights = [p["capacity_tpd"] * (1 + (p["since"] - 2000) / 25) for p in plants]
    parts = split(f["ppe"] - 38.40, weights)  # 38.40 is the head office, depots and vehicles
    lines = [f"{p['name']}: ₹{money(v)} crore." for p, v in zip(plants, parts)]
    return ["The net block at the year end was spread across the plants as follows, with ₹38.40 crore at the head "
            "office and depots."] + lines + [
        "Title deeds of all freehold land and buildings are held in the name of the Company. Land at Mandideep, "
        "Butibori, Akola and Kota is held on long leases from the state industrial development corporations, and "
        "the lease deeds are registered in the name of the Company."]


def revenue_by_channel(f: dict) -> list[str]:
    revenue = f["fy26"]["revenue"]
    states = [(name, share) for name, share, _, _ in STATES]
    parts = split(revenue - 104.60, [share for _, share in states])
    channels = split(revenue - 104.60, [80.4, 9.1, 7.2, 3.3])
    return [
        "Revenue from customers in India by state: " + "; ".join(
            f"{name} ₹{money(v)} crore" for (name, _), v in zip(states, parts)) + ". Revenue from exports was ₹104.60 crore.",
        "Revenue from customers in India by channel: " + "; ".join(
            f"{name} ₹{money(v)} crore" for name, v in zip(
                ["distributors serving general trade", "modern trade", "institutional customers", "e-commerce and quick commerce"],
                channels)) + ".",
        "Revenue is recognised at a point in time, when control of the goods passes to the customer. Distributor "
        "schemes and discounts of ₹86.40 crore have been deducted from revenue. There are no contracts with a "
        "financing component, and no performance obligations remained unsatisfied at the year end.",
    ]


def inventory_by_location(sheet: dict, f: dict) -> list[str]:
    rng = random.Random(71)
    plants = sheet["plants"]
    raw = split(f["inventory"][0], [p["capacity_tpd"] * rng.uniform(0.7, 1.3) for p in plants])
    return ["Raw materials were held at the plants as follows: " + "; ".join(
        f"{p['name']} ₹{money(v)} crore" for p, v in zip(plants, raw)) + ". Finished goods were held at the plants "
        "and in the eighteen depots. All inventories are hypothecated to "
        "Satpura Co-operative Bank Ltd. as security for working capital loans."]


SEGMENT_DETAIL = {
    "oils": [
        "Edible Oils is our largest business. We sold about 1.39 lakh tonnes of packaged oil during the year, 4% more "
        "than last year. Refined soybean oil remains the largest product, but kachi ghani mustard oil grew faster, "
        "helped by the small 200 ml bottle for first-time buyers. Prices of packaged oil were cut twice in the first "
        "half, when imported oil was cheap, and raised once in September after mustard seed prices rose.",
        "Competition comes from national brands, which spend heavily on television advertising, and from loose oil "
        "sold by local mills. Our advantages are our network in smaller towns and the trust our brands have earned "
        "in central India over two decades.",
    ],
    "flour": [
        "Packaged Flour grew fastest of our three businesses. Volumes rose about 6% to 2.6 lakh tonnes, most of the "
        "increase coming from the new Dewas line. The 10 kg pack, launched for Maharashtra, now makes up 22% of atta "
        "sales there. Margins improved as the new line, which is more efficient than our older mills, took on a "
        "larger share of production.",
        "Wheat prices stayed firm for most of the year because government procurement was high. We bought most of "
        "our wheat directly from procurement centres near the mills, which kept our costs below those of mills that "
        "buy through traders.",
    ],
    "spices": [
        "Spices and Ready Mixes is our smallest business but earns the highest margin. Revenue crossed ₹130 crore in "
        "the third quarter for the first time, helped by festive gift packs, which sold 1.8 lakh units. The poha and "
        "upma mixes launched in July reached 4,100 outlets by September and about 9,600 by the end of the year.",
        "We plan to build a new spices plant at Akola during FY 2026-27, which will be our first spices plant in "
        "Maharashtra and will cut the cost of supplying our fastest growing market.",
    ],
}


def governance_more() -> list[dict]:
    return [
        para("Board Diversity and Succession", [
            "The Board believes that a mix of skills, experience, backgrounds and genders leads to better decisions. "
            "The policy on Board diversity, approved in 2019, asks the Nomination and Remuneration Committee to "
            "consider diversity when it recommends new Directors, and to keep at least two women on the Board. Four of "
            "the present nine Directors are women.",
            "The Committee keeps a succession plan for the Managing Director, the Chief Financial Officer and the heads "
            "of each business and function, which it reviews every year. For each role it has identified people within "
            "the Company who could take it on now and in three years, and the development they need.",
        ]),
    ]


CSR_MORE = [
    "Monitoring. Each project has a named manager at the nearest plant, who visits the project every month and "
    "reports progress against its targets. The CSR Committee reviewed all projects in October 2025 and April 2026, "
    "and visited two of them.",
    "Impact assessment. The farmer soil-testing project, which has cost more than ₹1 crore over its life, was "
    "assessed by an independent agency during the year. The agency surveyed 600 farmers and found that those who "
    "followed the soil health card advice used 12% less fertiliser on average, with no loss of yield, and saved "
    "about ₹1,900 an acre.",
    "Plans for next year. The CSR Committee has approved a budget of ₹3.10 crore for FY 2026-27, including a new "
    "project to provide clean drinking water in twenty villages near the Akola site.",
]

PRINCIPLES_MORE = {
    "Principle 1": [
        "Conflicts of interest. Directors and senior managers declare their interests in other businesses every year "
        "and whenever they change. No conflict of interest was reported during the year. The Company paid ₹0.71 crore "
        "to non-executive Directors as sitting fees and commission, and made no political contributions.",
        "Training. Besides the Code of Conduct, 1,140 employees in sales, procurement and accounts were trained on the "
        "anti-bribery policy and on fair dealing with suppliers, and all Directors attended a session on insider "
        "trading rules.",
    ],
    "Principle 5": [
        "Grievances. Employees and contract workers can raise a complaint about working conditions, wages or "
        "discrimination with the plant's grievance committee, through a toll-free number or in writing to the head "
        "of human resources. Twenty-one complaints were received during the year, of which twenty were resolved.",
        "Equal opportunity. The Company's policy forbids discrimination on grounds of caste, religion, gender, "
        "disability or place of origin in hiring, pay and promotion. All plants have ramps and accessible toilets, "
        "and the Company employs 38 people with disabilities.",
    ],
    "Principle 7": [
        "The Company's positions on public policy are decided by the Managing Director after discussion with the "
        "Board. They are made only through industry associations or in response to public consultations, and are "
        "recorded in the minutes of the Risk Management Committee.",
    ],
    "Principle 9": [
        "Data privacy. Consumer and distributor data collected through the helplines and the ordering application "
        "is stored on servers in India and used only to serve the customer. There was no data breach during the year, "
        "and no complaint about data privacy.",
        "Product information. Every pack carries the maximum retail price, the date of packing, the best-before date, "
        "the batch number and the consumer helpline number. Oil packs also state the oils used, as the labelling "
        "rules require.",
    ],
    "Principle 2": [
        "Research and capital spending on more sustainable products and processes was ₹4.20 crore during the year, "
        "mainly for the condensate recovery and briquette boiler projects and for lighter, recyclable pouches.",
        "About 62% of the Company's raw materials by value were bought from sources within 300 km of the plant that "
        "used them, which keeps freight, and the emissions that come with it, low.",
    ],
    "Principle 3": [
        "Wages. All permanent employees, men and women alike, are paid at least the minimum wage, and the ratio of "
        "the median pay of women to that of men in the same grades was 0.97. Every employee had a performance and "
        "career development review during the year.",
        "Well-being. The Company spent 0.42% of revenue on the well-being of employees, including health insurance, "
        "the health centres at the larger plants, and subsidised meals. All plants have trained first-aiders on every "
        "shift and an ambulance on call.",
    ],
    "Principle 4": [
        "Farmers are engaged through village meetings before each sowing season, at which the assured price is "
        "announced, and through the SMS advice service. Distributors meet the Company's senior management at an "
        "annual conference and at regional meetings each quarter. Consumers are reached through our helplines and "
        "through surveys at weekly markets.",
    ],
    "Principle 6": [
        "Energy use for the Company as a whole was about 3.1 lakh MWh of electricity and fuel together, and the energy "
        "used per tonne of product was 4.1% lower than last year. Water drawn was about 9.6 lakh kilolitres, all from "
        "groundwater and municipal supply, none from areas of water stress as defined by the Central Ground Water "
        "Board.",
        "Air emissions from the boilers are measured every month by an accredited laboratory, and all were within the "
        "limits set by the pollution control boards. The Company generated 3,860 tonnes of waste, of which 91% was "
        "recycled or reused, mainly as cattle feed and as fuel.",
    ],
    "Principle 8": [
        "Social impact assessments are carried out for every CSR project costing more than ₹1 crore. No project of "
        "the Company required the acquisition of land from farmers or the resettlement of any family; the Akola site "
        "was bought from the state industrial development corporation.",
    ],
}


def agm_back_matter(sheet: dict) -> list[dict]:
    agm = sheet["agm"]
    return [
        para("Attendance Slip", [
            f"{sheet['report_number']} Annual General Meeting, {agm['date']}, at {agm['time']}, at {agm['venue']}.",
            "Folio No. or DP ID and Client ID: ______________. Name and address of the member: ______________. "
            "Number of shares held: ______.",
            "I hereby record my presence at the Annual General Meeting of the Company. Signature of the member or "
            "proxy: ______________.",
            "Members are requested to bring this slip to the meeting and hand it over at the entrance, duly signed. "
            "No gifts or coupons will be given at the meeting.",
        ], page_break=True),
        para("Route to the Venue", [
            "Hotel Narmada Residency is on the A.B. Road, about 2 km north of the Vijay Nagar square and 9 km from "
            "Indore railway station. From the airport, take the ring road to the Vijay Nagar square and turn left onto "
            "the A.B. Road; the hotel is on the right, after the second petrol pump. Parking is available in the hotel's "
            "basement, and the meeting will be held in the Malwa hall on the first floor.",
        ]),
    ]


# --- Fuller notes, community work and the ten-year summary --------------------------------------

RISK_NOTE = [
    "Credit risk. Credit risk is the risk that a customer fails to pay. Most sales are to distributors who pay in "
    "advance or within fifteen days, and each distributor has a credit limit set by the regional sales head and "
    "reviewed every quarter. Institutional customers are given credit only against a bank guarantee or after a "
    "review of their accounts. The allowance for expected credit losses is based on the Company's history of bad "
    "debts, adjusted for the current economic outlook; bad debts written off during the year were ₹0.38 crore.",
    "Liquidity risk. Liquidity risk is the risk that the Company cannot pay its debts when they fall due. The "
    "treasury team prepares a cash forecast every week and keeps unused working capital limits of at least ₹100 "
    "crore. Of the Company's borrowings at the year end, the working capital loans and ₹21.40 crore of term loans "
    "fall due within one year, ₹64.20 crore between one and three years, and the rest between three and five "
    "years. Trade payables are due within ninety days.",
    "Interest rate risk. About 60% of the Company's borrowings carry floating rates linked to the lenders' "
    "benchmark rates. The Company does not use interest rate swaps; it repays floating rate loans first when it "
    "has surplus cash.",
    "Foreign currency risk. The Company imports crude edible oil, which is priced in US dollars, and exports spices "
    "and soybean meal. Imports are mostly paid for within thirty days of shipment, and the Company buys forward "
    "cover for about half of its import payments when the order is placed. A 1% fall in the value of the rupee "
    "against the US dollar would have reduced profit before tax by about ₹1.10 crore during the year.",
    "Commodity price risk. The Company does not trade in commodity derivatives. It manages commodity price risk "
    "through forward buying of physical stock and frequent price revisions, as described in the Management "
    "Discussion and Analysis.",
]

BENEFITS_MORE = [
    "Sensitivity. A rise of half a percentage point in the discount rate would reduce the gratuity obligation by "
    "₹0.86 crore, and a fall of the same amount would increase it by ₹0.92 crore. A rise of half a point in the "
    "rate of salary growth would increase the obligation by ₹0.90 crore.",
    "Maturity. The weighted average duration of the gratuity obligation is 7.8 years. The Company expects to pay "
    "₹2.35 crore of gratuity during FY 2026-27 and to contribute ₹2.60 crore to the gratuity fund, which is "
    "managed by an insurance company.",
    "Provident fund. The Company contributed ₹6.95 crore to the government-administered provident fund during the "
    "year. It has no obligation beyond these contributions.",
]

TAX_MORE = [
    "Deferred tax. The deferred tax liability of ₹41.20 crore arises mainly because depreciation allowed for tax is "
    "higher than depreciation in the books (₹46.35 crore), partly offset by provisions for employee benefits that "
    "will be deductible only when paid (₹4.30 crore) and the allowance for expected credit losses (₹0.85 crore).",
    "The Company's income tax assessments have been completed up to the assessment year 2022-23. There is no "
    "dispute pending on income tax, apart from minor rectification requests.",
]

SEGMENT_MORE = [
    "Segment assets at the year end were: Edible Oils ₹712.40 crore, Packaged Flour ₹448.65 crore, and Spices and "
    "Ready Mixes ₹186.90 crore; unallocated assets, mainly cash and investments, were the rest. Segment liabilities "
    "were: Edible Oils ₹186.25 crore, Packaged Flour ₹84.30 crore, and Spices and Ready Mixes ₹38.65 crore.",
    "Capital expenditure by segment during the year was: Edible Oils ₹28.40 crore, Packaged Flour ₹52.85 crore, "
    "Spices and Ready Mixes ₹22.40 crore, and the head office and depots ₹4.25 crore.",
]

KMP_MORE = [
    "Remuneration of key management personnel during the year: Rajendra Malviya, Managing Director, ₹3.38 crore; "
    "Kavita Shrivastava, Whole-time Director and Chief Financial Officer, ₹2.31 crore; Neha Agrawal, Company "
    "Secretary, ₹0.84 crore; the rest being contributions to provident fund and gratuity for all three. Commission "
    "to non-executive Directors of ₹0.45 crore, approved by the Board, will be paid after the Annual General Meeting.",
]

COMMUNITY_WORK = [
    "runs a weekly health clinic for the families of contract workers, staffed by a doctor and a nurse",
    "has adopted the primary health centre in the nearby village and paid for its solar power and water purifier",
    "trained {n} women from nearby villages in making papad and pickles, and buys their output for its canteen",
    "built toilets for girls in {n} government schools within ten kilometres of the plant",
    "runs a free evening coaching centre for Class 10 students from the town, with about {n} students this year",
    "gave {n} farmers' families seed and fodder after the floods in August",
    "cleaned and deepened the village tank next to the plant, which now holds water until March",
    "pays for a school bus that brings about {n} children from three hamlets to the government high school",
]


def community_by_plant(sheet: dict) -> list[dict]:
    rng = random.Random(83)
    lines = []
    for p in sheet["plants"]:
        work = rng.sample(COMMUNITY_WORK, 2)
        lines.append(f"{p['name']}. The plant " + work[0].format(n=rng.randint(12, 90)) + ", and "
                     + work[1].format(n=rng.randint(12, 90)) + f". Its employees gave about {rng.randint(300, 1800)} "
                     "hours of voluntary work during the year.")
    return [para("Community Work at the Plants", [
        "Besides the Company's CSR projects, each plant supports the community around it. Plant managers decide "
        "this work with the village panchayat or the municipal ward, and employees take part in their own time."]
        + lines)]


def agm_items_more(sheet: dict, f: dict) -> list[str]:
    return [
        f"Item 2. The Board has recommended a final dividend of ₹{sheet['dividend_per_share']:.2f} per equity share for "
        f"FY 2025-26, which comes to ₹{money(f['dividend'])} crore, or {pct(f['dividend'], f['fy26']['pat'])} of the "
        "profit for the year. This is within the range set by the Dividend Distribution Policy.",
        "Item 3. Mr. Vikram Singh Rathore has been a Director since 2018 and chairs the Stakeholders' Relationship "
        "Committee. Details are given in the section on Directors seeking re-appointment. Except Mr. Rathore, none "
        "of the Directors is interested in this resolution.",
    ]


def ten_year_summary(sheet: dict, f: dict) -> list[dict]:
    """The only other table in the report: ten years of headline figures."""
    years = {"FY17": (1690.30, 41.85), "FY18": (1825.55, 46.20), "FY19": (2026.35, 52.10), "FY20": (1930.85, 55.40),
             "FY21": (2104.60, 61.25)}
    years.update({y: (sheet["history"][y]["revenue"], sheet["history"][y]["pat"]) for y in ["FY22", "FY23", "FY24"]})
    years["FY25"] = (f["fy25"]["revenue"], f["fy25"]["pat"])
    years["FY26"] = (f["fy26"]["revenue"], f["fy26"]["pat"])
    rows = [[y, money(r), money(p), f"{p / r * 100:.1f}"] for y, (r, p) in years.items()]
    return [table_block("Ten-Year Financial Summary (₹ crore)", rows,
                        ["Year", "Revenue from operations", "Net profit", "Net profit margin (%)"], [40, 50, 40, 40],
                        ["Revenue dipped in FY 2019-20, when the Company closed its old Bhopal refinery and moved that "
                         "work to its other plants, and has grown every year since."]) | {"page_break": True}]
