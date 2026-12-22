#!/usr/bin/env python3
"""Open the latest Claude Code sessions as cmux workspaces, each waiting for a y/n before resuming.

  claude-sessions.py load [-n 10] [--skip ID ...] [--include-open] [--dry-run]   (run inside cmux)
  claude-sessions.py ask SESSION_ID                          (what each workspace runs)
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import textwrap
import time
from pathlib import Path

PROJECTS = Path.home() / ".claude" / "projects"
LIVE_RECORDS = Path.home() / ".claude" / "sessions"
RECAP_TAIL = re.compile(r"\s*\(turn off recaps in /config\)\s*$")


def _ps(*args):
    try:
        return subprocess.run(["ps", *args], capture_output=True, text=True, check=False).stdout
    except OSError:
        return ""


def _is_claude(comm):
    # macOS reports the versioned binary path, or a retitled name like "claude bg-spare".
    first = comm.strip().split(" ", 1)[0]
    return os.path.basename(first) == "claude" or "/claude/versions/" in comm


def busy_ids():
    """Sessions already open somewhere: a live claude process, or one of our own prompts."""
    ids = set()
    for rec_path in LIVE_RECORDS.glob("*.json"):
        try:
            rec = json.loads(rec_path.read_text())
        except (OSError, ValueError):
            continue
        pid, sid = rec.get("pid"), rec.get("sessionId")
        if isinstance(pid, int) and isinstance(sid, str) and _is_claude(_ps("-o", "comm=", "-p", str(pid))):
            ids.add(sid)
    me = Path(__file__).name
    for line in _ps("-axo", "args=").splitlines():
        parts = line.split()
        for i, part in enumerate(parts[:-2]):
            if part.endswith(me) and parts[i + 1] == "ask":
                ids.add(parts[i + 2])
    return ids


def session_info(path):
    custom = ai = first_prompt = cwd = recap = None
    with path.open(errors="replace") as f:
        for line in f:
            if not any(k in line for k in ('"title"', "Title", '"cwd"', '"user"', "away_summary")):
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            kind = rec.get("type")
            if kind == "custom-title":
                custom = rec.get("customTitle") or custom
            elif kind == "ai-title":
                ai = rec.get("aiTitle") or ai
            elif rec.get("subtype") == "away_summary" and isinstance(rec.get("content"), str):
                recap = RECAP_TAIL.sub("", rec["content"]).strip() or recap
            if cwd is None and rec.get("cwd"):
                cwd = rec["cwd"]
            if first_prompt is None and kind == "user" and not rec.get("isMeta"):
                content = rec.get("message", {}).get("content")
                if isinstance(content, list):
                    content = " ".join(c.get("text", "") for c in content if isinstance(c, dict))
                if isinstance(content, str) and content.strip() and not content.lstrip().startswith("<"):
                    first_prompt = " ".join(content.split())
    return {
        "id": path.stem,
        "title": custom or ai or (first_prompt or "untitled")[:40],
        "prompt": first_prompt or "",
        "recap": recap,
        "cwd": cwd if cwd and os.path.isdir(cwd) else str(Path.home()),
        "mtime": path.stat().st_mtime,
    }


def workspace_titles():
    try:
        out = subprocess.run(["cmux", "workspace", "list", "--json"], capture_output=True, text=True, check=False).stdout
        return {w.get("title") for w in json.loads(out).get("workspaces", [])}
    except (OSError, ValueError, AttributeError):
        return set()


def latest(n, skip, skip_titles=frozenset()):
    files = sorted(PROJECTS.glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for p in files:
        if p.stem in skip:
            continue
        info = session_info(p)
        if info["title"] in skip_titles:
            continue
        if info["prompt"] or info["title"] != "untitled":
            out.append(info)
        if len(out) == n:
            break
    return out


def find(session_id):
    for p in PROJECTS.glob(f"*/{session_id}.jsonl"):
        return session_info(p)
    sys.exit(f"No session {session_id}")


def load(args):
    if not os.environ.get("CMUX_SOCKET_PATH") and not os.environ.get("CMUX_WORKSPACE_ID"):
        print("Note: run this from a cmux terminal, or cmux will refuse the connection.")
    me = shlex.quote(str(Path(__file__).resolve()))
    # A workspace whose prompt was answered "no" has no process left to find, so its title is the trace.
    busy, titles = busy_ids(), workspace_titles()
    if args.dry_run:
        for s in latest(args.n, set(args.skip)):
            is_open = s["id"] in busy or s["title"] in titles
            print(f"{'open ' if is_open else 'load '} {s['id'][:8]}  {s['title']}")
        return
    if args.include_open:
        busy, titles = set(), set()
    for s in latest(args.n, set(args.skip) | busy, titles):
        cmd = f"{me} ask {s['id']}"
        subprocess.run(
            ["cmux", "workspace", "create", "--name", s["title"], "--cwd", s["cwd"],
             "--command", cmd, "--focus", "false"],
            check=False,
        )
        print(f"+ {s['title']}")


def ask(args):
    s = find(args.session_id)
    age = time.strftime("%a %d %b %H:%M", time.localtime(s["mtime"]))
    print(f"\n  {s['title']}\n  last active {age}")
    if s["recap"]:
        print("\n  recap:")
        print(textwrap.fill(s["recap"], width=76, initial_indent="    ", subsequent_indent="    "))
    elif s["prompt"]:
        print(f"  started with: {s['prompt'][:200]}")
    try:
        answer = input("\n  Resume this session? [y/N] ").strip().lower()
    except EOFError:
        answer = ""
    if answer in ("y", "yes"):
        os.execvp("claude", ["claude", "--resume", s["id"]])
    print(f"\n  Not loaded. Later: claude --resume {s['id']}\n")
    shell = os.environ.get("SHELL", "/bin/zsh")
    os.execvp(shell, [shell, "-l"])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("load")
    lp.add_argument("-n", type=int, default=10)
    lp.add_argument("--skip", nargs="*", default=[])
    lp.add_argument("--include-open", action="store_true", help="also load sessions already open elsewhere")
    lp.add_argument("--dry-run", action="store_true", help="list what would load, marking sessions already open")
    lp.set_defaults(fn=load)
    ap_ask = sub.add_parser("ask")
    ap_ask.add_argument("session_id")
    ap_ask.set_defaults(fn=ask)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
