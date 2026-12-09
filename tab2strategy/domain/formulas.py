"""Shared Tableau calculation and physical identifier grammar."""

import re

# A plain SQL column or table name. Anything else needs review, never quoting tricks.
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*\Z")
# A field reference inside a Tableau formula: [Field Name].
REFERENCE = re.compile(r"\[([^\[\]]+)\]")
# A whole formula that is one aggregate of one field, e.g. COUNT([Unique Key]).
AGGREGATE = re.compile(r"(COUNT|SUM|AVG|MIN|MAX)\s*\(\s*\[([^\[\]]+)\]\s*\)", re.I)
# SUM(IF [col] = "value" THEN 1 ELSE 0 END) / COUNT([key]): the share of rows
# where a column has one value.
CONDITIONAL_RATIO = re.compile(
    r"SUM\s*\(\s*IF\s+\[([^\[\]]+)\]\s*=\s*\"([^\"]*)\"\s+THEN\s+1\s+ELSE\s+0\s+END\s*\)\s*/\s*COUNT\s*\(\s*\[([^\[\]]+)\]\s*\)",
    re.I,
)
# Tableau datatypes that SUM, AVG, MIN and MAX accept.
NUMERIC = {"integer", "real", "decimal"}
