"""End-to-end checks of align.py and the hook, through their command lines, on a temporary ledger root."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
ALIGN = REPO / "skills" / "aligned-work" / "tools" / "align.py"
HOOK = REPO / "hooks" / "align_hook.py"


def run(env: dict, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *args], env=env, input=stdin, capture_output=True, text=True
    )


@pytest.fixture
def env(tmp_path: Path) -> dict:
    env = {**os.environ, "ALIGN_ROOT": str(tmp_path)}
    env.pop("CLAUDE_CODE_SESSION_ID", None)
    run(env, str(ALIGN), "init", "ci", "--deadline", "5 min")
    run(env, str(ALIGN), "say", "ci", "can linting not include")
    run(env, str(ALIGN), "item", "ci", "U-1", "Secret scan is a step inside Linting")
    return env


def test_gate_red_until_ticked_with_evidence(env: dict) -> None:
    assert run(env, str(ALIGN), "gate", "ci").returncode == 1
    assert (
        run(env, str(ALIGN), "tick", "ci", "I-1", "done").returncode != 0
    )  # no evidence
    run(env, str(ALIGN), "tick", "ci", "I-1", "done", "--evidence", "run 123")
    assert run(env, str(ALIGN), "gate", "ci").returncode == 0


def test_unanswered_scope_keeps_gate_red(env: dict) -> None:
    run(env, str(ALIGN), "tick", "ci", "I-1", "done", "--evidence", "run 123")
    run(env, str(ALIGN), "scope", "ci", "new security_checks.yml job")
    assert run(env, str(ALIGN), "gate", "ci").returncode == 1
    run(env, str(ALIGN), "answer", "ci", "S-1", "no", "U-1")
    assert run(env, str(ALIGN), "gate", "ci").returncode == 0


def test_hook_blocks_paraphrased_brief_and_allows_current_one(env: dict) -> None:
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


def test_hook_blocks_handoff_until_aligned(env: dict) -> None:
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


def test_sessions_isolate_same_slug_and_close_independently(env: dict) -> None:
    def handoff(session: str) -> int:
        event = {
            "tool_name": "Bash",
            "tool_input": {"command": "gh pr create"},
            "session_id": session,
        }
        return run(env, str(HOOK), stdin=json.dumps(event)).returncode

    a = {**env, "CLAUDE_CODE_SESSION_ID": "session-a"}
    b = {**env, "CLAUDE_CODE_SESSION_ID": "session-b"}
    assert handoff("session-b") == 0  # A legacy ACTIVE file also exists.
    for args in [
        ("init", "ci"),
        ("say", "ci", "check tests"),
        ("item", "ci", "U-1", "check tests"),
    ]:
        run(a, str(ALIGN), *args).check_returncode()
    assert handoff("session-a") == 2
    run(b, str(ALIGN), "init", "ci").check_returncode()
    assert handoff("session-b") == 0
    assert handoff("session-a") == 2
    run(b, str(ALIGN), "done", "ci").check_returncode()
    assert handoff("session-a") == 2
    run(
        a, str(ALIGN), "tick", "ci", "I-1", "done", "--evidence", "run 1"
    ).check_returncode()
    assert handoff("session-a") == 0


def test_brief_requires_full_current_text(env: dict) -> None:
    def brief() -> str:
        return run(env, str(ALIGN), "brief", "ci").stdout

    def send(text: str) -> int:
        event = {"tool_name": "SendMessage", "tool_input": {"message": text}}
        return run(env, str(HOOK), stdin=json.dumps(event)).returncode

    original = brief()
    assert send(original.splitlines()[0]) == 2
    assert send(original.replace("can linting not include", "add lint")) == 2
    run(
        env, str(ALIGN), "tick", "ci", "I-1", "waived", "--evidence", "user withdrew"
    ).check_returncode()
    assert send(original) == 2
    waived = brief()
    run(env, str(ALIGN), "scope", "ci", "split job").check_returncode()
    assert send(waived) == 2
    unanswered = brief()
    run(env, str(ALIGN), "answer", "ci", "S-1", "no", "U-1").check_returncode()
    assert send(unanswered) == 2
    assert "[refused] split job" in brief()
    assert send(brief() + "\nReport back.") == 0


def test_unknown_scope_answer_and_legacy_recovery(env: dict) -> None:
    path = Path(env["ALIGN_ROOT"]) / "ci" / "ledger.jsonl"
    before = path.read_bytes()
    result = run(env, str(ALIGN), "answer", "ci", "S-1", "yes", "U-1")
    assert result.returncode == 1
    assert "no scope question S-1" in result.stderr
    assert path.read_bytes() == before
    with path.open("a") as f:
        f.write(
            json.dumps({"kind": "answer", "id": "S-1", "ok": True, "source": "U-1"})
            + "\n"
        )
    run(env, str(ALIGN), "scope", "ci", "new question").check_returncode()
    gate = run(env, str(ALIGN), "gate", "ci")
    assert gate.returncode == 1
    assert "S-1 unanswered" in gate.stdout
    run(env, str(ALIGN), "answer", "ci", "S-1", "no", "U-1").check_returncode()
    assert "S-1 unanswered" not in run(env, str(ALIGN), "gate", "ci").stdout


def test_concurrent_items_all_survive(env: dict) -> None:
    def add(number: int) -> str:
        result = run(env, str(ALIGN), "item", "ci", "U-1", f"concurrent item {number}")
        result.check_returncode()
        return result.stdout.strip()

    with ThreadPoolExecutor(max_workers=8) as executor:
        ids = set(executor.map(add, range(20)))
    assert ids == {f"I-{i}" for i in range(2, 22)}
    brief = run(env, str(ALIGN), "brief", "ci").stdout
    assert brief.count("[open] concurrent item ") == 20


def test_second_init_cannot_silently_replace_active_task(env: dict) -> None:
    result = run(env, str(ALIGN), "init", "another-task")
    assert result.returncode == 1
    assert "ledger ci is active" in result.stderr
    assert not (Path(env["ALIGN_ROOT"]) / "another-task").exists()
    run(env, str(ALIGN), "done", "ci").check_returncode()
    run(env, str(ALIGN), "init", "another-task").check_returncode()
