"""Signal K for legal documents. Each entry is a word start: "terminat" counts
"terminate", "termination" and "terminated". English, Hindi and Marathi."""

KEYWORDS = [
    "shall", "must", "terminat", "penalt", "indemn", "liab", "breach", "forfeit",
    "default", "compensat", "notice", "arbitrat", "dispute", "jurisdiction", "obligat",
    # Hindi
    "करेगा", "करेगी", "होगा", "होगी", "समाप्त", "जुर्माना", "दायित्व", "उल्लंघन", "नोटिस",
    "विवाद", "शर्त",
    # Marathi
    "करेल", "राहील", "बंधनकारक", "दंड", "जबाबदार", "उल्लंघन", "नोटीस", "वाद", "अट",
]
