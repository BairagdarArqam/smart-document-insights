NAME = "Business"
FOCUS = "decisions, action items with owners and dates, money involved, targets and milestones"
WARNING_FOCUS = ("risks to the plan: dependencies, tight deadlines, cost overruns, "
                 "assumptions without evidence, open issues")

# The report template (Reports view): one heading per line, with the question that is
# searched to find the passages for it. The report cites only those passages.
REPORT_ID = "business_review"
REPORT_NAME = "Business review"
REPORT_HEADINGS = [
    ("Purpose",
     "What is this document for, and who is it from?"),
    ("Decisions",
     "What was decided or proposed?"),
    ("Action items",
     "What actions are planned, with owners and dates?"),
    ("Money and targets",
     "What costs, prices, investments and targets are mentioned?"),
    ("Risks and open issues",
     "What risks, dependencies or open issues are mentioned?"),
]
