"""Facts the Overview extracts from financial documents: results, annual reports, loan
letters. Only the kind names go into the map prompt, so each name says what it holds;
the descriptions are for us. The kinds follow what the fact sheets of our financial test
documents show readers need: figures with their period and change, dividends, plants and
capacity, what moved the costs, the terms of a loan, and liabilities that may come due."""

FACT_KINDS = {
    "metric": "revenue, profit, EBITDA, margin or EPS for a period, and its change",
    "dividend": "dividend per share, total payout, record or payment date",
    "operations": "plants, lines, capacity, utilisation, depots, sites bought or closed",
    "cost": "raw-material prices, write-downs, one-off charges: what moved profit",
    "debt": "loan amount, interest rate, repayment, moratorium, security, covenants",
    "liability": "tax demands, disputes, contingent liabilities, guarantees, audit remarks",
    "party": "the company, lender, borrower, auditor or directors",
    "date": "period ends, board and AGM dates, due dates, validity",
}
