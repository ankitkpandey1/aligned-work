#!/usr/bin/env python3
"""Instruction ledger: the user's words verbatim, each instruction a checkbox, ticked with evidence.

State: $ALIGN_ROOT/<slug>/ledger.jsonl (default ~/.aligned-work). Append-only; folds give the current view.
Stdlib only, python3 >= 3.10. Every verb prints a short result; `table` and `gate` exit 1 when not aligned.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("ALIGN_ROOT", Path.home() / ".aligned-work"))
ACTIVE = ROOT / "ACTIVE"
STATUSES = ("open", "done", "miss", "waived")


def ledger(slug: str) -> Path:
    return ROOT / slug / "ledger.jsonl"


def append(slug: str, rec: dict) -> None:
    rec["at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    with ledger(slug).open("a") as f:
        f.write(json.dumps(rec) + "\n")


def records(slug: str) -> list[dict]:
    path = ledger(slug)
    if not path.exists():
        sys.exit(f"no ledger for {slug}: run `align.py init {slug}`")
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def fold(slug: str) -> dict:
    """Current state: user messages, instructions with their latest tick, scope asks with their answer."""
    view: dict = {"deadline": None, "says": {}, "items": {}, "scope": {}}
    for r in records(slug):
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
            view["scope"][r["id"]]["ok"] = r["ok"]
    return view


def next_id(prefix: str, existing: dict) -> str:
    return f"{prefix}-{len(existing) + 1}"


def version(view: dict) -> str:
    """Short hash of the instructions: a brief quoting an older ledger is stale."""
    text = json.dumps({k: v["text"] for k, v in view["items"].items()}, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def cmd_init(a: argparse.Namespace) -> None:
    (ROOT / a.slug).mkdir(parents=True, exist_ok=True)
    append(a.slug, {"kind": "init", "deadline": a.deadline})
    ACTIVE.write_text(a.slug)
    print(f"ledger {a.slug} active; deadline {a.deadline or 'none'}")


def cmd_say(a: argparse.Namespace) -> None:
    sid = next_id("U", fold(a.slug)["says"])
    append(a.slug, {"kind": "say", "id": sid, "text": a.text})
    print(sid)


def cmd_item(a: argparse.Namespace) -> None:
    view = fold(a.slug)
    if a.source not in view["says"]:
        sys.exit(f"{a.source} is not a recorded user message; `say` it first")
    iid = next_id("I", view["items"])
    append(a.slug, {"kind": "item", "id": iid, "source": a.source, "text": a.text})
    print(iid)


def cmd_tick(a: argparse.Namespace) -> None:
    if a.status != "open" and not a.evidence:
        sys.exit(
            "a tick needs --evidence (a run id, sha, path:line or the user's words)"
        )
    if a.id not in fold(a.slug)["items"]:
        sys.exit(f"no instruction {a.id}")
    append(
        a.slug, {"kind": "tick", "id": a.id, "status": a.status, "evidence": a.evidence}
    )
    print(f"{a.id} {a.status}")


def cmd_scope(a: argparse.Namespace) -> None:
    view = fold(a.slug)
    sid = next_id("S", view["scope"])
    append(a.slug, {"kind": "scope", "id": sid, "text": a.text})
    print(f"{sid}: ask the user before building: {a.text}")


def cmd_answer(a: argparse.Namespace) -> None:
    view = fold(a.slug)
    if a.source not in view["says"]:
        sys.exit(f"{a.source} is not a recorded user message")
    append(
        a.slug, {"kind": "answer", "id": a.id, "ok": a.ok == "yes", "source": a.source}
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
    view = fold(a.slug)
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


def cmd_brief(a: argparse.Namespace) -> None:
    view = fold(a.slug)
    print(
        f"ALIGN-LEDGER {a.slug} v{version(view)}: the user's instructions, verbatim. Build nothing else."
    )
    for iid, v in view["items"].items():
        print(
            f"- {iid} [{v['status']}] {v['text']}  (user: \"{view['says'][v['source']]}\")"
        )
    if view["deadline"]:
        print(f"Deadline: {view['deadline']}. Report before overrunning it, not after.")


def cmd_gate(a: argparse.Namespace) -> None:
    left = blockers(fold(a.slug))
    for line in left:
        print(line)
    print("aligned" if not left else f"{len(left)} not aligned")
    sys.exit(1 if left else 0)


def cmd_done(a: argparse.Namespace) -> None:
    if ACTIVE.exists() and ACTIVE.read_text().strip() == a.slug:
        ACTIVE.unlink()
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
    a.fn(a)


if __name__ == "__main__":
    main()
