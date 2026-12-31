"""Copilot preToolUse hook: before `git commit`, require up-to-date CLI docs and user review of doc changes."""
import json
import re
import subprocess
import sys

DOCS = ["docs", "README.md"]


def respond(decision, reason):
    print(json.dumps({"permissionDecision": decision, "permissionDecisionReason": reason}))
    sys.exit(0)


def command_text(payload):
    args = payload.get("toolArgs", payload.get("tool_input", ""))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return args
    return args.get("command", "") if isinstance(args, dict) else str(args)


def main():
    payload = json.load(sys.stdin)
    if not re.search(r"\bgit\b[^;&|\n]*\bcommit\b", command_text(payload)):
        return
    check = subprocess.run(
        [sys.executable, "-m", "unittest", "-q", "tests.test_docs"], capture_output=True, text=True, timeout=45
    )
    if check.returncode:
        respond("deny", "docs/cli.md is out of date with itemizeit/cli.py. Update the docs, show the user the "
                        "documentation diff for review, then commit.\n" + check.stderr[-1500:])
    changed = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all", "--", *DOCS], capture_output=True, text=True
    ).stdout.split("\n")
    changed = [line[3:] for line in changed if line]
    if changed:
        respond("ask", "Documentation changed; review before committing: " + ", ".join(changed))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # A crashing hook would silently deny; ask instead.
        respond("ask", f"Docs pre-commit hook failed ({e}); review before committing.")
