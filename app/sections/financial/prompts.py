NAME = "Financial"
FOCUS = "key figures with their periods, growth or decline, debt, and repayment terms"
WARNING_FOCUS = ("red flags: losses, falling revenue or margins, rising debt, defaults, "
                 "impairments, auditor qualifications, strict loan covenants or penalties")

# The report template (Reports view): one heading per line, with the question that is
# searched to find the passages for it. The report cites only those passages.
REPORT_ID = "financial_review"
REPORT_NAME = "Financial review"
REPORT_HEADINGS = [
    ("Revenue and profit",
     "What were revenue and profit for each period, and how did they change?"),
    ("Margins and costs",
     "What are the margins and main costs, and how did they move?"),
    ("Debt and borrowings",
     "How much debt is there, at what rate, and how is it repaid?"),
    ("Red flags",
     "What losses, defaults, penalties, disputes or auditor concerns are mentioned?"),
]
