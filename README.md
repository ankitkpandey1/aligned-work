# aligned-work

A Claude Code plugin for keeping delegated work tied to the original request. It pairs each instruction with the user’s exact words, carries those words into agent briefs, and checks the ledger before a pull-request hand-off.

If the user says “put the scan inside the existing lint job,” the ledger keeps that sentence beside the checkbox. A delegate gets both. If the user later withdraws the instruction, its status changes to `waived`, and the hook rejects the old brief.

## Load it in Claude Code

You need Git, Python 3.10+ with the standard `sqlite3` module, and Claude Code with plugin support and `CLAUDE_CODE_SESSION_ID` in Bash subprocesses. From the project you want Claude to work on, run the following commands. The clone stays outside your project.

```bash
git clone https://github.com/ankitkpandey1/aligned-work.git "$HOME/aligned-work"
claude --plugin-dir "$HOME/aligned-work"
```

In that session, invoke the skill with a short task name, then give Claude the request.

```text
/aligned-work:aligned-work lint-scan
Put the scan inside the existing lint job. Keep its current triggers.
```

The skill guides Claude through recording the request, making a checkbox for each instruction, and attaching evidence as work finishes. The hook takes effect once the ledger is initialized. Use the same `--plugin-dir` option when launching future sessions. [Claude Code session environment](https://code.claude.com/docs/en/env-vars)

## Try the ledger in a terminal

This example checks a real property of the clone. Run it from the repository root. The temporary state directory keeps the example separate from your work.

```bash
export ALIGN_ROOT="$(mktemp -d)"
A=skills/aligned-work/tools/align.py

python3 "$A" init license-check
python3 "$A" say license-check 'Confirm the plugin manifest declares Apache-2.0.'
python3 "$A" item license-check U-1 'Verify the license field'
python3 "$A" gate license-check
```

The gate prints the open item and exits with status 1. Inspect the manifest, record the matching line as evidence, and run the gate again.

```bash
match=$(grep -n '"license": "Apache-2.0"' .claude-plugin/plugin.json) &&
  python3 "$A" tick license-check I-1 done --evidence ".claude-plugin/plugin.json:$match"
python3 "$A" table license-check
python3 "$A" gate license-check
python3 "$A" done license-check
unset ALIGN_ROOT
```

With the item complete, the gate prints `aligned` and exits with status 0. Closing the task keeps its ledger on disk.

## What the hook checks

| Before Claude calls | What must be true |
| --- | --- |
| `Agent`, `Task`, or `SendMessage` | The prompt or message contains the full output of `align.py brief <slug>`. The brief includes instruction status, source wording, scope decisions, and any deadline. Copy it again after a change. |
| `Bash` with a recognized `gh pr create`, `gh pr ready`, or `gh pr edit … --add-label` command | Every recorded instruction is `done` or `waived`, and every recorded scope question has an answer. |

A blocked hook exits with status 2 and tells Claude what needs attention. For a human-readable breakdown, use `align.py table <slug>`. Both `table` and `gate` exit with status 1 while blockers remain.

The agent chooses which instructions to record and supplies the evidence. The CLI requires evidence text for a completed, missed, or waived item. A reviewer still needs to decide whether that evidence proves the work. The Bash hook matches command text. Aliases, wrapper scripts, direct API calls, and commands run outside Claude Code fall outside its coverage.

## Changes of scope

1. Record a proposed addition with `align.py scope <slug> "<proposal>"`. It returns an ID such as `S-1` and the gate stays blocked.
2. Ask the user. Record their reply with `say`, then run `align.py answer <slug> S-1 yes U-2` or use `no`, substituting the reply’s actual ID.
3. If the user withdraws an existing instruction, use `align.py tick <slug> I-1 waived --evidence U-2`. The next brief shows the updated decision.

## Storage and upgrades

Ledgers are append-only JSONL under `~/.aligned-work`. Set `ALIGN_ROOT` **before starting Claude** to choose another directory for both the CLI and hook. Source messages and evidence are stored there as plain text.

Each Claude session has its own active task and ledgers under `.sessions/<session-hash>/<slug>/`. Two sessions can use the same slug independently. Within one session, close the active slug with `done` before starting a different one. Concurrent commands in the same session share a SQLite lock while reading or updating the JSONL.

Standalone invocations without a Claude session ID use `$ALIGN_ROOT/<slug>/ledger.jsonl`, the layout used by version 0.1.0. After upgrading, finish an existing 0.1.0 task from a standalone terminal and initialize new Claude tasks inside their session. Older answers that referenced a nonexistent scope question produce a warning during replay. The original record stays on disk and the question still needs a valid answer if it is created later.

## Development

From the repository root, run the CLI and hook regression tests and validate the plugin metadata. The tests use temporary ledgers and send tool events directly to the hook.

```bash
python3 -m pip install pytest
python3 -m pytest tests
claude plugin validate . --profile directory
```

Licensed under [Apache 2.0](LICENSE).
