#!/usr/bin/env python3
"""PreToolUse guard for the active instruction ledger in a Claude Code session."""

import json
import os
import re
import sqlite3
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "skills" / "aligned-work" / "tools"
sys.path.insert(0, str(TOOLS))
import align  # noqa: E402

HANDOFF = re.compile(r"\bgh\s+pr\s+(create|ready)\b|\bgh\s+pr\s+edit\b.*--add-label")


def block(reason: str) -> None:
    print(f"aligned-work: {reason}", file=sys.stderr)
    sys.exit(2)


def main() -> None:
    event = json.load(sys.stdin)
    tool, inp = event.get("tool_name", ""), event.get("tool_input", {})
    delegation = tool in ("Agent", "Task", "SendMessage")
    if not delegation and not (
        tool == "Bash" and HANDOFF.search(inp.get("command", ""))
    ):
        return

    root = align.session_root(
        event.get("session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID")
    )
    active = root / "ACTIVE"
    if not root.exists():
        return
    with align.locked(root):
        if not active.exists():
            return
        slug = active.read_text(encoding="utf-8")
        path = align.ledger(root, slug)
        if not path.is_file():
            block(f"active ledger {slug} is missing")
        view = align.fold(path)
        if delegation:
            text = inp.get("prompt") or inp.get("message") or inp.get("content") or ""
            if not isinstance(text, str) or align.brief(slug, view) not in text:
                block(
                    f"paste the full current output of `align.py brief {slug}` into the message"
                )
        else:
            left = align.blockers(view)
            if left:
                block("not aligned, so no hand-off yet:\n" + "\n".join(left))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, sqlite3.Error) as err:
        block(f"cannot check ledger: {err}")
