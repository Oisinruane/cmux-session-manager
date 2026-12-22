#!/usr/bin/env python3
"""Open the latest Claude Code sessions as cmux workspaces, each waiting for a keypress before resuming.

  claude-sessions.py load [-n 10] [--skip ID ...] [--include-open] [--dry-run]   (run inside cmux)
  claude-sessions.py tidy [--dry-run] [--refresh]   prompts back into empty workspaces, duplicates closed
  claude-sessions.py ask SESSION_ID       (what each workspace runs)
"""
import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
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


SHELLS = {"login", "zsh", "bash", "sh", "fish"}


def workspace_procs():
    """Each workspace's ref, title, process names and pids, from `cmux top`."""
    try:
        out = subprocess.run(["cmux", "top", "--all", "--processes", "--flat", "--format", "tsv"],
                             capture_output=True, text=True, check=False).stdout
    except OSError:
        return []
    spaces, current = [], None
    for line in out.splitlines():
        f = line.split("\t")
        if len(f) < 7:
            continue
        kind, ident, name = f[3], f[4], f[6]
        if kind == "workspace":
            current = {"ref": ident, "title": name, "procs": set(), "pids": set()}
            spaces.append(current)
        elif kind == "process" and current is not None:
            current["procs"].add(os.path.basename(name))
            if ident.isdigit():
                current["pids"].add(ident)
    return spaces


def prompt_session(args_line):
    """The session id if this command line is exactly `<python> …/claude-sessions.py ask <id>`."""
    parts = args_line.split()
    for i in range(1, len(parts) - 2):
        if os.path.basename(parts[i]) == Path(__file__).name and parts[i + 1] == "ask" and i + 3 == len(parts):
            return parts[i + 2]
    return None


def waiting_prompt(w):
    """A workspace's session id when it holds nothing but a waiting prompt (never one running Claude)."""
    if "claude" in w["procs"] or not w["procs"] <= SHELLS | {"Python", "python3", "python"}:
        return None
    ids = {prompt_session(_ps("-o", "args=", "-p", pid).strip()) for pid in w.get("pids", ())}
    ids.discard(None)
    return ids.pop() if len(ids) == 1 else None


def plan_tidy(spaces, sessions, busy, refresh=False):
    """(action, workspace, session) for every idle-shell workspace, plus waiting prompts with refresh."""
    free, open_titles = {}, set()
    for s in sessions:
        if s["id"] in busy:
            open_titles.add(s["title"])
        else:
            free.setdefault(s["title"], []).append(s)
    plan = []
    by_id = {s["id"]: s for s in sessions}
    for w in spaces:
        if refresh and w.get("prompt_id") in by_id:
            plan.append(("refresh", w, by_id[w["prompt_id"]]))
            continue
        if not w["procs"] <= SHELLS:
            continue
        if free.get(w["title"]):
            plan.append(("prompt", w, free[w["title"]].pop(0)))
        elif w["title"] in open_titles:
            plan.append(("close", w, None))
        else:
            plan.append(("leave", w, None))
    return plan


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


def tidy(args):
    me = shlex.quote(str(Path(__file__).resolve()))
    spaces = workspace_procs()
    if args.refresh:
        for w in spaces:
            w["prompt_id"] = waiting_prompt(w)
    plan = plan_tidy(spaces, latest(100, set()), busy_ids(), refresh=args.refresh)
    for action, w, s in plan:
        print(f"{action:7} {w['ref']:24} {w['title']}")
        if args.dry_run:
            continue
        if action in ("prompt", "refresh"):
            # Replaces whatever the pane runs, so it also clears a command a restore left half-typed.
            subprocess.run(["cmux", "respawn-pane", "--workspace", w["ref"], "--command", f"{me} ask {s['id']}"],
                           check=False)
        elif action == "close":
            subprocess.run(["cmux", "workspace", "close", w["ref"], "--force"], check=False)
    if not plan:
        print("Nothing to tidy.")


def wait_for_start():
    """Block until Enter or Space; every other key, Ctrl-C included, is ignored."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    if not sys.stdin.isatty():
        sys.stdin.readline()
        return
    import termios
    import tty
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        while os.read(fd, 1) not in (b"\r", b"\n", b" "):
            pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def ask(args):
    s = find(args.session_id)
    age = time.strftime("%a %d %b %H:%M", time.localtime(s["mtime"]))
    if sys.stdout.isatty():
        print("\033[2J\033[H", end="")  # drop the typed `exec … ask` line left by tidy
    print(f"\n  {s['title']}\n  last active {age}\n")
    # One unbroken line: the terminal wraps it to the pane's width, and a copy comes out clean.
    if s["recap"]:
        print(f"  {s['recap']}")
    elif s["prompt"]:
        print(f"  started with: {s['prompt'][:200]}")
    print("\n  Press Enter or Space to resume.", flush=True)
    wait_for_start()
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    os.execvp("claude", ["claude", "--resume", s["id"]])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("load")
    lp.add_argument("-n", type=int, default=10)
    lp.add_argument("--skip", nargs="*", default=[])
    lp.add_argument("--include-open", action="store_true", help="also load sessions already open elsewhere")
    lp.add_argument("--dry-run", action="store_true", help="list what would load, marking sessions already open")
    lp.set_defaults(fn=load)
    tp = sub.add_parser("tidy")
    tp.add_argument("--dry-run", action="store_true", help="show what would change")
    tp.add_argument("--refresh", action="store_true", help="also restart prompts already waiting (after a code change)")
    tp.set_defaults(fn=tidy)
    ap_ask = sub.add_parser("ask")
    ap_ask.add_argument("session_id")
    ap_ask.set_defaults(fn=ask)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
