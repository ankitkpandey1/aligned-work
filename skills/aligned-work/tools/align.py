#!/usr/bin/env python3
"""Instruction ledger: the user's words verbatim, each instruction a checkbox, ticked with evidence.

Append-only JSONL under $ALIGN_ROOT (default ~/.aligned-work), scoped by Claude Code session.
Stdlib only, python3 >= 3.10. Every verb prints a short result; `table` and `gate` exit 1 when not aligned.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(os.environ.get("ALIGN_ROOT", Path.home() / ".aligned-work"))

STATUSES = ("open", "done", "miss", "waived")


def session_root(session_id: str | None) -> Path:
    if session_id:
        key = hashlib.sha256(session_id.encode()).hexdigest()
        return ROOT / ".sessions" / key
    return ROOT


def ledger(root: Path, slug: str) -> Path:
    if (
        not slug.strip()
        or slug
        in (".", "..", ".sessions", "ACTIVE", ".ACTIVE.tmp", ".ledger-lock.sqlite3")
        or Path(slug).name != slug
    ):
        raise ValueError("slug must be a single directory name")
    return root / slug / "ledger.jsonl"


@contextmanager
def locked(root: Path):
    # SQLite provides a process-scoped lock on both Windows and Unix. The
    # ledger stays JSONL. Closing the connection releases the reservation.
    with closing(sqlite3.connect(root / ".ledger-lock.sqlite3", timeout=30)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        yield


def append(path: Path, rec: dict) -> None:
    rec["at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def records(path: Path) -> list[dict]:
    if not path.exists():
        sys.exit(
            f"no ledger for {path.parent.name}: run `align.py init {path.parent.name}`"
        )
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def fold(path: Path) -> dict:
    """Current state: user messages, instructions with their latest tick, scope asks with their answer."""
    view: dict = {"deadline": None, "says": {}, "items": {}, "scope": {}}
    for r in records(path):
        kind = r["kind"]
        if kind == "init":
            view["deadline"] = r.get("deadline")
        elif kind == "say":
            view["says"][r["id"]] = r["text"]
        elif kind == "item":
            view["items"][r["id"]] = {**r, "status": "open", "evidence": ""}
        elif kind == "tick":
            view["items"][r["id"]].update(status=r["status"], evidence=r["evidence"])
        elif kind == "scope":
            view["scope"][r["id"]] = {**r, "ok": None}
        elif kind == "answer":
            if r["id"] not in view["scope"]:
                # Older clients could append an answer before its question existed.
                print(f"ignoring answer for unknown scope {r['id']}", file=sys.stderr)
                continue
            view["scope"][r["id"]]["ok"] = r["ok"]
    return view


def next_id(prefix: str, existing: dict) -> str:
    return f"{prefix}-{len(existing) + 1}"


def cmd_init(a: argparse.Namespace) -> None:
    active = a.root / "ACTIVE"
    if active.exists():
        current = active.read_text(encoding="utf-8")
        if current != a.slug:
            sys.exit(
                f"ledger {current} is active; close it with `align.py done {current}` first"
            )
    a.path.parent.mkdir(parents=True, exist_ok=True)
    append(a.path, {"kind": "init", "deadline": a.deadline})
    pending = a.root / ".ACTIVE.tmp"
    pending.write_text(a.slug, encoding="utf-8")
    pending.replace(active)
    print(f"ledger {a.slug} active; deadline {a.deadline or 'none'}")


def cmd_say(a: argparse.Namespace) -> None:
    sid = next_id("U", fold(a.path)["says"])
    append(a.path, {"kind": "say", "id": sid, "text": a.text})
    print(sid)


def cmd_item(a: argparse.Namespace) -> None:
    view = fold(a.path)
    if a.source not in view["says"]:
        sys.exit(f"{a.source} is not a recorded user message; `say` it first")
    iid = next_id("I", view["items"])
    append(a.path, {"kind": "item", "id": iid, "source": a.source, "text": a.text})
    print(iid)


def cmd_tick(a: argparse.Namespace) -> None:
    if a.status != "open" and not a.evidence:
        sys.exit(
            "a tick needs --evidence (a run id, sha, path:line or the user's words)"
        )
    if a.id not in fold(a.path)["items"]:
        sys.exit(f"no instruction {a.id}")
    append(
        a.path, {"kind": "tick", "id": a.id, "status": a.status, "evidence": a.evidence}
    )
    print(f"{a.id} {a.status}")


def cmd_scope(a: argparse.Namespace) -> None:
    view = fold(a.path)
    sid = next_id("S", view["scope"])
    append(a.path, {"kind": "scope", "id": sid, "text": a.text})
    print(f"{sid}: ask the user before building: {a.text}")


def cmd_answer(a: argparse.Namespace) -> None:
    view = fold(a.path)
    if a.id not in view["scope"]:
        sys.exit(f"no scope question {a.id}")
    if a.source not in view["says"]:
        sys.exit(f"{a.source} is not a recorded user message")
    append(
        a.path, {"kind": "answer", "id": a.id, "ok": a.ok == "yes", "source": a.source}
    )
    print(f"{a.id} {'allowed' if a.ok == 'yes' else 'refused'} by {a.source}")


def blockers(view: dict) -> list[str]:
    out = [
        f"{i} {v['status']}: {v['text']}"
        for i, v in view["items"].items()
        if v["status"] in ("open", "miss")
    ]
    out += [
        f"{s} unanswered: {v['text']}"
        for s, v in view["scope"].items()
        if v["ok"] is None
    ]
    return out


def cmd_table(a: argparse.Namespace) -> None:
    view = fold(a.path)
    mark = {"done": "✅", "miss": "❌", "open": "⏳", "waived": "➖"}
    print("| # | Your words | Instruction | State | Evidence |\n|---|---|---|---|---|")
    for iid, v in view["items"].items():
        words = view["says"][v["source"]][:80].replace("|", "/")
        print(
            f"| {iid} | {words} | {v['text']} | {mark[v['status']]} | {v['evidence']} |"
        )
    for sid, v in view["scope"].items():
        state = {None: "⏳ ask", True: "✅ allowed", False: "❌ refused"}[v["ok"]]
        print(f"| {sid} | (not asked for) | {v['text']} | {state} | |")
    sys.exit(1 if blockers(view) else 0)


def brief(slug: str, view: dict) -> str:
    lines = [
        f'- {iid} [{v["status"]}] {v["text"]}  (user: "{view["says"][v["source"]]}")'
        for iid, v in view["items"].items()
    ]
    for sid, scope in view["scope"].items():
        decision = {None: "unanswered", True: "allowed", False: "refused"}[scope["ok"]]
        lines.append(f"- {sid} [{decision}] {scope['text']}")
    if view["deadline"]:
        lines.append(
            f"Deadline: {view['deadline']}. Report before overrunning it, not after."
        )
    body = "\n".join(lines)
    version = hashlib.sha256(body.encode()).hexdigest()[:8]
    header = f"ALIGN-LEDGER {slug} v{version}: the user's instructions, verbatim. Build nothing else."
    return "\n".join([header, *lines])


def cmd_brief(a: argparse.Namespace) -> None:
    print(brief(a.slug, fold(a.path)))


def cmd_gate(a: argparse.Namespace) -> None:
    left = blockers(fold(a.path))
    for line in left:
        print(line)
    print("aligned" if not left else f"{len(left)} not aligned")
    sys.exit(1 if left else 0)


def cmd_done(a: argparse.Namespace) -> None:
    active = a.root / "ACTIVE"
    if active.exists() and active.read_text(encoding="utf-8") == a.slug:
        active.unlink()
    print(f"{a.slug} closed")


def main() -> None:
    p = argparse.ArgumentParser(prog="align.py")
    sub = p.add_subparsers(dest="verb", required=True)
    for name, fn, args in [
        ("init", cmd_init, [("slug",), ("--deadline",)]),
        ("say", cmd_say, [("slug",), ("text",)]),
        ("item", cmd_item, [("slug",), ("source",), ("text",)]),
        ("tick", cmd_tick, [("slug",), ("id",), ("status",), ("--evidence",)]),
        ("scope", cmd_scope, [("slug",), ("text",)]),
        ("answer", cmd_answer, [("slug",), ("id",), ("ok",), ("source",)]),
        ("table", cmd_table, [("slug",)]),
        ("brief", cmd_brief, [("slug",)]),
        ("gate", cmd_gate, [("slug",)]),
        ("done", cmd_done, [("slug",)]),
    ]:
        sp = sub.add_parser(name)
        for arg in args:
            kw: dict = {"default": ""} if arg[0].startswith("--") else {}
            if arg[0] == "status":
                kw["choices"] = STATUSES
            if arg[0] == "ok":
                kw["choices"] = ("yes", "no")
            sp.add_argument(*arg, **kw)
        sp.set_defaults(fn=fn)
    a = p.parse_args()
    a.root = session_root(os.environ.get("CLAUDE_CODE_SESSION_ID"))
    try:
        a.path = ledger(a.root, a.slug)
        a.root.mkdir(parents=True, exist_ok=True)
        with locked(a.root):
            a.fn(a)
    except (ValueError, OSError, sqlite3.Error) as err:
        p.exit(1, f"aligned-work: {err}\n")


if __name__ == "__main__":
    main()
