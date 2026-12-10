---
name: aligned-work
description: Get work done without drifting from what the user said. Keeps the user's words verbatim in a ledger, turns each into a checkbox, refuses briefs that paraphrase them, refuses hand-off (PR, review-ready, QA) until every box is ticked with evidence, and asks before building anything nobody asked for. Use for any multi-step or delegated task, "do exactly what I said", "alignment check", "tick each box", or after the user says the work drifted.
argument-hint: <slug>
---

# aligned-work

Drift is rarely one big mistake. It is a design choice nobody authorised, a brief that paraphrases the user,
a one-minute edit sent through a builder and four review rounds, and a status reply instead of a fix.
This skill blocks each one with a ledger and a hook.

`A="${CLAUDE_SKILL_DIR}/tools/align.py"` (stdlib, python3 >= 3.10)

## 1. Every user message, verbatim, first
```bash
python3 "$A" init <slug> --deadline "<their limit, their words>"   # once
python3 "$A" say <slug> "<the message, typos kept>"                  # every message -> U-n
python3 "$A" item <slug> U-n "<one instruction, as a checkbox>"       # each instruction in it -> I-n
```
- **A question with a verb is an instruction.** "can linting not include X" means put X in linting.
  If it really is a question and the answer changes what gets built, ask once, now.
- A message that only reacts ("why this?", "hold up?") still gets `say`: it usually points at a missed item.
- A later message overrides an earlier one. Mark the old item `waived` with the new U-n as evidence.

## 2. Nothing nobody asked for
Before building any file, job, rule, scope widening or "while I'm here" fix that no I-n names:
```bash
python3 "$A" scope <slug> "<what and why>"    # then ask the user in one line
python3 "$A" answer <slug> S-n yes|no U-n     # their reply, recorded
```
The default is the smaller change. Widening a rule they asked to loosen, or splitting a check into a new
job they asked to fold in, is scope, not judgement.

## 3. Size picks the route
- Under ~20 changed lines with a clear spot: the lead does it now, in this turn. No builder, no review loop.
- Bigger: delegate, and every brief starts with the `brief` output. The hook refuses a brief without the
  full current brief, including its instruction rows and scope decisions.
```bash
python3 "$A" brief <slug>
```

## 4. The deadline is part of the instruction
State the plan's time beside the deadline before starting. If a step will overrun, say so before it
starts, with the cut you recommend, never after. Queue time is still time to the user.

## 5. Tick, then hand off
```bash
python3 "$A" tick <slug> I-n done|miss|waived --evidence "<run id | sha | path:line | U-n>"
python3 "$A" table <slug>     # show this to the user before review or QA; exit 1 = not aligned
python3 "$A" gate <slug>      # the hook runs this before gh pr create / ready / --add-label
```
`miss` is honest and allowed in the table, but `gate` stays red until it is fixed or the user waives it.
A tick without evidence is refused. "Verified locally" is evidence of a local run only. Say which.

## 6. Status replies
Answer "what is the hold-up" with the table and the next action, never with only the next action.
After `gate` is green and the work is handed off: `python3 "$A" done <slug>`.

## Where this came from
One CI session (2026-12-10). The user said "can linting not include" and got two separate jobs. They
asked to unblock a settings rule and got it narrowed, widened and patched across six review rounds.
A one-line YAML move went through a builder and a reviewer while the user waited. Each section above
blocks one of those.
