"""Overview instructions for financial documents (results, annual reports, loan letters)."""

NAME = "Financial"
# The headline figures are named because, without them, the model filed every line of
# the results table (finance costs, depreciation, tax) as a "metric" and left EBITDA out;
# and a loan letter's security value was lost among its other terms.
FOCUS = ("the headline figures for each period (revenue, EBITDA and its margin, net profit, "
         "EPS) and how they changed, not every line of a results table; dividends, plants, "
         "capacity and capital spending; the costs or events that moved profit; borrowings "
         "with their rate, repayment, and the security with its value; and tax demands or "
         "other contingent liabilities")
WARNING_FOCUS = ("red flags: losses, falling revenue, margins or cash flow, rising debt, "
                 "defaults, penal interest or strict covenants, tax demands, disputes and "
                 "contingent liabilities, inventory write-downs, plant shutdowns, auditor "
                 "qualifications")

# The report template (Reports view): one heading per line, with the question that is
# searched to find the passages for it. The report cites only those passages.
REPORT_ID = "financial_review"
REPORT_NAME = "Financial review"
REPORT_HEADINGS = [
    ("Revenue and profit",
     "What were revenue and profit for each period, and how did they change?"),
    ("Margins and costs",
     "What are the margins, and which costs, prices or one-off items moved them?"),
    ("Operations and capital spending",
     "Which plants, lines, capacity or sites were added, used or closed, and at what cost?"),
    ("Dividends",
     "What dividend was declared per share, and what is the total payout?"),
    ("Debt and borrowings",
     "How much is borrowed, at what interest rate, with what repayment and security?"),
    ("Red flags and contingent liabilities",
     "What losses, defaults, penalties, tax demands, disputes or auditor concerns are mentioned?"),
]
