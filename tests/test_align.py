"""End-to-end checks of align.py and the hook, through their command lines, on a temporary ledger root."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ALIGN = REPO / "skills" / "aligned-work" / "tools" / "align.py"
HOOK = REPO / "hooks" / "align_hook.py"


def run(env: dict, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *args], env=env, input=stdin, capture_output=True, text=True
    )


def setup() -> dict:
    env = {**os.environ, "ALIGN_ROOT": tempfile.mkdtemp()}
    run(env, str(ALIGN), "init", "ci", "--deadline", "5 min")
    run(env, str(ALIGN), "say", "ci", "can linting not include")
    run(env, str(ALIGN), "item", "ci", "U-1", "Secret scan is a step inside Linting")
    return env


def test_gate_red_until_ticked_with_evidence() -> None:
    env = setup()
    assert run(env, str(ALIGN), "gate", "ci").returncode == 1
    assert (
        run(env, str(ALIGN), "tick", "ci", "I-1", "done").returncode != 0
    )  # no evidence
    run(env, str(ALIGN), "tick", "ci", "I-1", "done", "--evidence", "run 123")
    assert run(env, str(ALIGN), "gate", "ci").returncode == 0


def test_unanswered_scope_keeps_gate_red() -> None:
    env = setup()
    run(env, str(ALIGN), "tick", "ci", "I-1", "done", "--evidence", "run 123")
    run(env, str(ALIGN), "scope", "ci", "new security_checks.yml job")
    assert run(env, str(ALIGN), "gate", "ci").returncode == 1
    run(env, str(ALIGN), "answer", "ci", "S-1", "no", "U-1")
    assert run(env, str(ALIGN), "gate", "ci").returncode == 0


def test_hook_blocks_paraphrased_brief_and_allows_current_one() -> None:
    env = setup()
    para = json.dumps(
        {"tool_name": "Agent", "tool_input": {"prompt": "add a secret scan job"}}
    )
    assert run(env, str(HOOK), stdin=para).returncode == 2
    brief = run(env, str(ALIGN), "brief", "ci").stdout
    ok = json.dumps({"tool_name": "Agent", "tool_input": {"prompt": brief + "\ngo"}})
    assert run(env, str(HOOK), stdin=ok).returncode == 0
    run(env, str(ALIGN), "say", "ci", "also ruff")
    run(env, str(ALIGN), "item", "ci", "U-2", "bump ruff pin")
    assert run(env, str(HOOK), stdin=ok).returncode == 2  # stale brief


def test_hook_blocks_handoff_until_aligned() -> None:
    env = setup()
    cmd = json.dumps(
        {
            "tool_name": "Bash",
            "tool_input": {"command": "gh pr edit 1 --add-label review-ready"},
        }
    )
    assert run(env, str(HOOK), stdin=cmd).returncode == 2
    run(env, str(ALIGN), "tick", "ci", "I-1", "done", "--evidence", "run 123")
    assert run(env, str(HOOK), stdin=cmd).returncode == 0
    other = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git status"}})
    assert run(env, str(HOOK), stdin=other).returncode == 0
