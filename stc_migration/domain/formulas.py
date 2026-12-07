"""Shared Tableau calculation and physical identifier grammar."""

import re

IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*\Z")
REFERENCE = re.compile(r"\[([^\[\]]+)\]")
AGGREGATE = re.compile(r"(COUNT|SUM|AVG|MIN|MAX)\s*\(\s*\[([^\[\]]+)\]\s*\)", re.I)
CONDITIONAL_RATIO = re.compile(
    r"SUM\s*\(\s*IF\s+\[([^\[\]]+)\]\s*=\s*\"([^\"]*)\"\s+THEN\s+1\s+ELSE\s+0\s+END\s*\)\s*/\s*COUNT\s*\(\s*\[([^\[\]]+)\]\s*\)",
    re.I,
)
NUMERIC = {"integer", "real", "decimal"}
