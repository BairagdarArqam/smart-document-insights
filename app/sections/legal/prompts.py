"""Overview instructions for legal documents (contracts, agreements, notices)."""

NAME = "Legal"
FOCUS = ("who the parties are, what each must do and pay, key dates and durations, how "
         "the agreement ends, and which law and courts apply")
WARNING_FOCUS = ("clauses that are one-sided, unusual or risky for a party: heavy "
                 "penalties, unlimited liability, automatic renewal, short notice, "
                 "forfeiture, missing protections")

# The report template (Reports view): one heading per line, with the question that is
# searched to find the passages for it. The report cites only those passages.
REPORT_ID = "contract_review"
REPORT_NAME = "Contract review"
REPORT_HEADINGS = [
    ("Parties and obligations",
     "Who are the parties, and what must each of them do and pay?"),
    ("Key dates and money",
     "What are the important dates, durations, amounts and payment terms?"),
    ("Risks",
     "Which clauses are one-sided, risky or unusual: penalties, liability, forfeiture, renewal?"),
    ("Termination",
     "How can the agreement be ended, with how much notice, and what happens then?"),
    ("Disputes and governing law",
     "Which law, courts or arbitration apply to disputes?"),
]
