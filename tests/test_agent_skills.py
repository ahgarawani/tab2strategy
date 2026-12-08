"""The agent skills: valid for Claude Code and Codex, identical in both places, accurate."""

from pathlib import Path
import re
import sys
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import sync_skills  # noqa: E402

SKILLS = sorted((ROOT / ".agents/skills").glob("*/SKILL.md"))


def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert match, f"{path}: no frontmatter"
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields, text[match.end() :]


class AgentSkillTests(TestCase):
    def test_there_are_skills_and_both_copies_are_identical(self):
        self.assertGreaterEqual(len(SKILLS), 10)
        self.assertEqual(
            sync_skills.differences(),
            [],
            "Run .venv/bin/python tools/sync_skills.py after editing .agents/skills/",
        )

    def test_frontmatter_meets_both_formats(self):
        for path in SKILLS:
            with self.subTest(path.parent.name):
                fields, body = frontmatter(path)
                self.assertEqual(set(fields), {"name", "description"})
                self.assertEqual(fields["name"], path.parent.name)
                self.assertRegex(fields["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertLessEqual(len(fields["name"]), 64)
                self.assertLessEqual(len(fields["description"]), 1024)
                self.assertNotIn("<", fields["description"])
                self.assertTrue(body.strip())

    def test_every_skill_is_listed_in_agents_md(self):
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for path in SKILLS:
            self.assertIn(f"`{path.parent.name}`", agents)

    def test_commands_the_skills_name_exist(self):
        from stc_migration.interfaces.control_cli import build_parser
        import argparse

        parser = build_parser()
        sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        commands = set(sub.choices)
        for path in SKILLS:
            text = path.read_text(encoding="utf-8")
            for name in re.findall(r"\./migrate (?:--json )?([a-z][a-z-]+)", text):
                with self.subTest(skill=path.parent.name, command=name):
                    self.assertIn(name, commands)
            for tool in re.findall(r"tools/([a-z_]+\.(?:py|sh))", text):
                with self.subTest(skill=path.parent.name, tool=tool):
                    self.assertTrue((ROOT / "tools" / tool).is_file())
            for doc in re.findall(r"`(docs/[a-z0-9/_-]+\.md)", text):
                with self.subTest(skill=path.parent.name, doc=doc):
                    self.assertTrue((ROOT / doc).is_file())

    def test_claude_md_imports_agents_md(self):
        self.assertIn("@AGENTS.md", (ROOT / "CLAUDE.md").read_text(encoding="utf-8"))
