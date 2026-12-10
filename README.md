# aligned-work

A Claude Code skill and hook that keep an agent doing what the user said.

- **Ledger:** every user message is stored verbatim, and each instruction becomes a checkbox (`align.py`).
- **Briefs:** a delegated brief must carry the current ledger (`ALIGN-LEDGER <slug> v<hash>`). Paraphrased or
  stale briefs are refused by the hook.
- **Scope:** anything no instruction names is recorded and asked about before it is built.
- **Hand-off:** `gh pr create`, `gh pr ready` and adding a label are refused until every box is ticked with evidence.
- **Size:** small edits are done by the lead directly; the deadline is stated before work starts.

Install as a plugin (`skills/` and `hooks/hooks.json`), or copy `skills/aligned-work` into `~/.claude/skills/`
and add `hooks/hooks.json`'s entry to your settings with the path filled in.

```bash
python3 skills/aligned-work/tools/align.py init ci --deadline "5 min"
python3 skills/aligned-work/tools/align.py say ci "can linting not include"
python3 skills/aligned-work/tools/align.py item ci U-1 "Secret scan is a step inside Linting"
python3 skills/aligned-work/tools/align.py table ci
```

Tests: `python3 -m pytest tests`.
