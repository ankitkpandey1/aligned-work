# aligned-work

[![CI](https://github.com/ankitkpandey1/aligned-work/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ankitkpandey1/aligned-work/actions/workflows/ci.yml)

Keep a user’s original instructions with the work as it moves between Claude Code agents. **aligned-work** records what the user said, rejects a delegate’s brief when those instructions change, and checks for unfinished items before a pull-request hand-off.

## What it catches

Suppose you ask Claude to put a scan inside your existing lint job. Later you say, “Skip the scan for now.” A delegate holding the first brief could still build it. With an active ledger, Claude records the correction and marks the instruction waived. Sending the old brief then produces the following hook response.

```text
aligned-work: paste the full current output of `align.py brief lint-scan` into the message
```

The updated brief carries both the new status and the wording behind the original instruction.

```text
- I-1 [waived] Put the scan in the existing lint job  (user: "Put the scan inside the existing lint job.")
```

You can see the same check run against a real hook subprocess in the [delegation regression test](tests/test_align.py).

## Install and use

Install from the project’s marketplace inside Claude Code.

```text
/plugin install aligned-work --marketplace ankitkpandey1/aligned-work
```

Run `/reload-plugins` if the skill is missing from the current session. Start a task by giving the skill a short ledger name, then send your request.

```text
/aligned-work:aligned-work lint-scan
```

> Put the scan inside the existing lint job. Keep its current triggers.

The runtime uses Python 3.10+ and its standard SQLite module. Session isolation needs a Claude Code version that exports `CLAUDE_CODE_SESSION_ID` to Bash. To try a checkout for a single session, launch `claude --plugin-dir /absolute/path/to/aligned-work`. [Claude Code installation reference](https://code.claude.com/docs/en/plugins/install)

## See a hand-off pass or fail

Run this example from a checkout in a Bash terminal. It uses a temporary ledger and checks a fact you can verify in this repository.

```bash
(
  export ALIGN_ROOT="$(mktemp -d)"
  align() { python3 skills/aligned-work/tools/align.py "$@"; }

  align init license-check
  align say license-check 'Confirm the manifest declares Apache-2.0.'
  align item license-check U-1 'Verify the license field'
  align gate license-check    # exits 1 and names I-1 as open

  match=$(grep -n '"license": "Apache-2.0"' .claude-plugin/plugin.json) || exit 1
  align tick license-check I-1 done --evidence ".claude-plugin/plugin.json:$match"
  align table license-check   # shows the source words, instruction, state, and evidence
  align gate license-check    # prints "aligned" and exits 0
  align done license-check
)
```

## Which actions are guarded?

| Action in Claude Code | Condition to proceed |
| --- | --- |
| Delegate via `Agent`, `Task`, or `SendMessage` | The message includes the full current output of `brief`, including instruction states, scope decisions, and any deadline. |
| Run a recognized `gh pr create`, `gh pr ready`, or `gh pr edit … --add-label` command via Bash | All recorded instructions are done or waived, and every scope question has an answer. |

The skill guides the agent through recording each user message (`say`), extracting instructions (`item`), and attaching evidence (`tick`). For a proposed addition, `scope` records the question. After the user replies, `answer` links the decision to the recorded reply. An unanswered question keeps the gate closed.

The hook checks ledger state and recognized command text. People still judge whether the agent captured every instruction and whether the cited evidence proves completion. Shell wrappers, aliases, and GitHub API calls outside those recognized commands fall outside the Bash guard. [Skill instructions](skills/aligned-work/SKILL.md) · [Hook implementation](hooks/align_hook.py)

## Where the data lives

Messages and evidence stay in local, append-only JSONL files under `~/.aligned-work`. Each Claude session has its own active task and ledger directory, so two sessions can reuse a task name. Concurrent writers within a session share a SQLite lock. Set `ALIGN_ROOT` before launching Claude to use a different storage location.

A standalone terminal without a Claude session ID uses `$ALIGN_ROOT/<slug>/ledger.jsonl`, the layout from v0.1.0. Finish an active v0.1.0 task there when upgrading. Use `done` to close the active task and keep its history.

## Contribute

Clone the repository, create a branch, and run the same lint, formatting, and subprocess tests as CI. Use a virtual environment for the development dependencies.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m pytest -q tests
```

For plugin packaging changes, also run `claude plugin validate . --profile directory`. Regression reports are easiest to reproduce with the ledger commands, expected outcome, and actual hook output. Use sample instructions in public reports. [Open an issue](https://github.com/ankitkpandey1/aligned-work/issues)

Licensed under [Apache 2.0](LICENSE).
