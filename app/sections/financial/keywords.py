"""Signal K for financial documents: words that signal risk or a change for the worse.
Word starts ("impair" also matches "impairment"), or phrases matched as text ("tax
demand"). English, Hindi and Marathi."""

KEYWORDS = [
    "loss", "impair", "debt", "default", "decline", "decrease", "penal", "overdue",
    "covenant", "contingent", "provision", "write-off", "written off", "write-down",
    "written down", "borrowing", "moratorium", "prepayment", "guarantee", "dispute",
    "litigation", "qualified opinion", "tax demand", "shutdown",
    # Hindi: loss, deficit, loan, debt, interest, penalty, arrears, decline
    "हानि", "घाटा", "कर्ज", "ऋण", "ब्याज", "दंड", "बकाया", "गिरावट",
    # Marathi: loss, arrears, interest, decline
    "तोटा", "थकबाकी", "व्याज", "घसरण",
]
