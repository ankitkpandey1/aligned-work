#!/usr/bin/env python3
"""PreToolUse guard for aligned-work. Active only while ~/.aligned-work/ACTIVE names a ledger.

- Agent / SendMessage: the brief must carry the current `ALIGN-LEDGER <slug> v<hash>` line (from `align.py brief`),
  so a delegate gets the user's words, not a paraphrase, and never a stale list.
- Bash: handing work on (gh pr create / gh pr ready / adding a label such as review-ready) needs `align.py gate` green.
Exit 2 blocks the call and shows the reason to the model.
"""

import json
import re
import subprocess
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
    if not align.ACTIVE.exists():
        return
    slug = align.ACTIVE.read_text().strip()
    event = json.load(sys.stdin)
    tool, inp = event.get("tool_name", ""), event.get("tool_input", {})
    if tool in ("Agent", "Task", "SendMessage"):
        text = inp.get("prompt") or inp.get("message") or ""
        want = f"ALIGN-LEDGER {slug} v{align.version(align.fold(slug))}"
        if want not in text:
            block(
                f"brief lacks `{want}`. Paste the output of `align.py brief {slug}` into it."
            )
    elif tool == "Bash" and HANDOFF.search(inp.get("command", "")):
        gate = subprocess.run(
            [sys.executable, str(TOOLS / "align.py"), "gate", slug],
            capture_output=True,
            text=True,
        )
        if gate.returncode:
            block(
                f"not aligned, so no hand-off yet:\n{gate.stdout}Tick each item with evidence or ask the user."
            )


if __name__ == "__main__":
    main()
