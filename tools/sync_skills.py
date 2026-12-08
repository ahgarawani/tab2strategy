"""Keep the Claude Code copy of the agent skills identical to the shared one.

The skills live in .agents/skills/ (read by Codex). Claude Code reads .claude/skills/.
Both use the same SKILL.md format; symbolic links break on Windows clones and Codex
refuses them, so this copies the files.

    .venv/bin/python tools/sync_skills.py          # copy
    .venv/bin/python tools/sync_skills.py --check  # exit 1 if the copies differ
"""

import filecmp
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".agents/skills"
COPY = ROOT / ".claude/skills"


def differences(source=SOURCE, copy=COPY):
    """Relative paths that differ, exist only in one copy, or are missing."""
    files = lambda base: (
        {p.relative_to(base) for p in base.rglob("*") if p.is_file()} if base.is_dir() else set()
    )
    a, b = files(source), files(copy)
    changed = {p for p in a & b if not filecmp.cmp(source / p, copy / p, shallow=False)}
    return sorted(str(p) for p in (a ^ b) | changed)


def sync(source=SOURCE, copy=COPY):
    if copy.exists():
        shutil.rmtree(copy)
    shutil.copytree(source, copy)


if __name__ == "__main__":
    if "--check" in sys.argv[1:]:
        found = differences()
        for path in found:
            print("differs:", path)
        sys.exit(1 if found else 0)
    sync()
    print(f"Copied {SOURCE.relative_to(ROOT)} to {COPY.relative_to(ROOT)}.")
