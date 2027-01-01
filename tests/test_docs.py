import argparse
import re
import unittest
from pathlib import Path

from itemizeit.cli import build_parser

DOC = (Path(__file__).resolve().parent.parent / "docs" / "cli.md").read_text(encoding="utf-8")


def sections() -> dict[str, str]:
    return {s.split("\n", 1)[0].strip(): s.split("\n## ")[0] for s in DOC.split("\n### ")[1:]}


def commands() -> dict[str, argparse.ArgumentParser]:
    parser = build_parser()
    return next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction)).choices


class CliDocsTest(unittest.TestCase):
    def test_commands_match_docs(self):
        """docs/cli.md documents exactly the CLI's commands."""
        self.assertEqual(set(sections()), set(commands()))
        for name in commands():
            self.assertIn(f"[`{name}`](#{name})", DOC)

    def test_arguments_are_documented(self):
        """Every option, argument, and choice appears in docs/cli.md."""
        for action in build_parser()._actions:
            for option in action.option_strings:
                self.assertIn(f"`{option}", DOC)
        for name, sub in commands().items():
            self.assert_documented(name, sub, sections()[name])

    def assert_documented(self, name: str, parser: argparse.ArgumentParser, section: str) -> None:
        for action in parser._actions:
            if isinstance(action, argparse._HelpAction):
                continue
            with self.subTest(command=name, argument=action.dest):
                for option in action.option_strings:
                    self.assertIn(f"`{option}", section)
                if action.option_strings:
                    continue
                if isinstance(action, argparse._SubParsersAction):
                    for sub_name, sub in action.choices.items():
                        self.assertIn(f"`{sub_name}", section)
                        self.assert_documented(f"{name} {sub_name}", sub, section)
                elif action.choices:
                    for choice in action.choices:
                        self.assertIn(f"`{choice}", section)
                else:
                    self.assertRegex(section, rf"\b{re.escape(action.dest.upper())}\b")

if __name__ == "__main__":
    unittest.main()
