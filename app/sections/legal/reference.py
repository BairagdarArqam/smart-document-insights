"""The checked list of Indian Acts for the legal section.

The LLM may only pick Acts from this list, by id. Unknown ids are thrown away, and the
name and link shown to the user always come from here, never from the LLM.

Each link is the Act's official page on India Code (indiacode.nic.in). The links and
titles were found on 15 Dec 2026 (the Maharashtra Stamp Act and the Easements Act on
16 Dec 2026) by web search restricted to indiacode.nic.in, where each result showed the
page title ("India Code: <Act name>") next to the handle URL; that title is kept in
`checked_title`. India Code is a JavaScript site, so a script fetching the page only sees
"India Code"; eval/check_links.py prints both so a person can open and compare.
"""

from pydantic import BaseModel

INDIA_CODE = "https://www.indiacode.nic.in/handle/123456789/"


class Act(BaseModel):
    id: str
    name: str
    url: str
    checked_title: str  # the page title seen when the link was checked
    about: str  # one line, so the LLM knows when the Act is relevant


def _act(act_id: str, name: str, handle: int, about: str, title: str | None = None) -> Act:
    return Act(id=act_id, name=name, url=f"{INDIA_CODE}{handle}",
               checked_title=f"India Code: {title or name}", about=about)


ACTS: list[Act] = [
    _act("contract_act_1872", "Indian Contract Act, 1872", 2187,
         "validity of contracts, breach, damages, indemnity, guarantee"),
    _act("specific_relief_act_1963", "Specific Relief Act, 1963", 1583,
         "court orders to perform a contract, injunctions"),
    _act("transfer_of_property_act_1882", "Transfer of Property Act, 1882", 2338,
         "sale, lease, mortgage and gift of immovable property"),
    _act("registration_act_1908", "Registration Act, 1908", 2190,
         "compulsory registration of documents such as leases over a year"),
    _act("indian_stamp_act_1899", "Indian Stamp Act, 1899", 15510,
         "central stamp duty law; states such as Maharashtra have their own Stamp Act "
         "for most instruments"),
    # India Code's page title for this Act has no year. Not the "Bombay Stamp Act, 1958"
    # page (handle 21126): that one is Gujarat's version of the same old Act.
    _act("maharashtra_stamp_act_1958", "Maharashtra Stamp Act, 1958", 22026,
         "stamp duty on agreements, leases and other instruments in Maharashtra",
         title="Maharashtra Stamp Act"),
    _act("easements_act_1882", "Indian Easements Act, 1882", 2349,
         "easements (rights of way, light, air) and licences to use property"),
    _act("arbitration_act_1996", "Arbitration and Conciliation Act, 1996", 1978,
         "arbitration clauses, arbitrators, awards"),
    _act("limitation_act_1963", "Limitation Act, 1963", 1565,
         "time limits for filing suits and claims"),
    _act("civil_procedure_code_1908", "Code of Civil Procedure, 1908", 2191,
         "civil court procedure and jurisdiction"),
    _act("maharashtra_rent_control_act_1999", "Maharashtra Rent Control Act, 1999", 15817,
         "tenancies and leave and licence agreements in Maharashtra"),
    _act("hindu_marriage_act_1955", "Hindu Marriage Act, 1955", 1560,
         "Hindu marriage and divorce, including mutual-consent divorce (section 13B)"),
    _act("special_marriage_act_1954", "Special Marriage Act, 1954", 1387,
         "civil marriage and divorce under the special law"),
    _act("hindu_minority_guardianship_act_1956", "Hindu Minority and Guardianship Act, 1956",
         1649, "guardianship and custody of Hindu minors"),
    _act("hindu_adoptions_maintenance_act_1956", "Hindu Adoptions and Maintenance Act, 1956",
         1638, "maintenance of wife, children and dependants among Hindus"),
    _act("family_courts_act_1984", "Family Courts Act, 1984", 1844,
         "family courts for marriage, custody and maintenance disputes"),
    _act("consumer_protection_act_2019", "Consumer Protection Act, 2019", 15256,
         "consumer rights, unfair contract terms, consumer commissions"),
    _act("information_technology_act_2000", "Information Technology Act, 2000", 1999,
         "electronic records and signatures, data security, cyber offences"),
    _act("dpdp_act_2023", "Digital Personal Data Protection Act, 2023", 22037,
         "processing of personal data, consent, data fiduciaries",
         title="Digital Personal Data Protection Act, 2023."),
    _act("companies_act_2013", "Companies Act, 2013", 2114,
         "companies, directors, board meetings, dividends"),
    _act("negotiable_instruments_act_1881", "Negotiable Instruments Act, 1881", 2189,
         "cheques, promissory notes, cheque dishonour (section 138)"),
    _act("insolvency_bankruptcy_code_2016", "Insolvency and Bankruptcy Code, 2016", 2154,
         "insolvency of companies and individuals",
         title="Insolvency and Bankruptcy Code, 2016."),
    _act("sarfaesi_act_2002",
         "Securitisation and Reconstruction of Financial Assets and Enforcement of "
         "Security Interest Act, 2002", 2006,
         "banks enforcing security for loans without court"),
    _act("cgst_act_2017", "Central Goods and Services Tax Act, 2017", 15689,
         "GST on supply of goods and services, GST invoices"),
    _act("sale_of_goods_act_1930", "Sale of Goods Act, 1930", 2390,
         "contracts for the sale of goods, warranties, delivery"),
    _act("code_on_wages_2019", "Code on Wages, 2019", 15793,
         "wages, minimum wages, bonus, payment of wages"),
    _act("industrial_relations_code_2020", "Industrial Relations Code, 2020", 22040,
         "employment terms, standing orders, layoffs, retrenchment"),
]

ACTS_BY_ID: dict[str, Act] = {act.id: act for act in ACTS}
