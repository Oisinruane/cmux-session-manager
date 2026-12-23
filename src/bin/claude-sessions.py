#!/usr/bin/env python3
"""Open the latest Claude Code sessions as cmux workspaces, each waiting for a keypress before resuming.

  claude-sessions.py load [-n 10] [--skip ID ...] [--include-open] [--dry-run]   (run inside cmux)
  claude-sessions.py tidy [--dry-run] [--refresh]   prompts back into empty workspaces, duplicates closed
  claude-sessions.py ask SESSION_ID       the prompt itself
  claude-sessions.py autostart            exit 0 if this shell should become the prompt (shell/claude-crew.zsh)
  claude-sessions.py hidden | unhide (ID ... | --all)   sessions removed from the list, kept out of `load`

Each workspace is tagged CLAUDE_CREW_SESSION=<id>; cmux re-applies workspace env to every shell it
recreates, so with the zsh hook the prompt comes back after every cmux restart on its own.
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
TAG = "CLAUDE_CREW_SESSION"
STATE = Path.home() / ".config" / "cmux" / "claude-crew" / "state.json"
INFO_CACHE = STATE.parent / "session-info.json"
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
        if not w["procs"] <= SHELLS or w.get("tag"):
            continue  # a tagged workspace gets its prompt from the zsh hook
        if free.get(w["title"]):
            plan.append(("prompt", w, free[w["title"]].pop(0)))
        elif w["title"] in open_titles:
            plan.append(("close", w, None))
        else:
            plan.append(("leave", w, None))
    return plan


def load_state():
    try:
        st = json.loads(STATE.read_text())
    except (OSError, ValueError):
        st = {}
    return {"listed": set(st.get("listed", [])), "hidden": set(st.get("hidden", []))}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({k: sorted(v) for k, v in st.items()}, indent=2) + "\n")


def workspace_tag(ref):
    try:
        out = subprocess.run(["cmux", "workspace", "env", ref, "--json"], capture_output=True, text=True, check=False).stdout
        return json.loads(out).get("env", {}).get(TAG)
    except (OSError, ValueError, AttributeError):
        return None


def present_sessions(spaces, sessions):
    """Sessions that have a workspace: by its tag, else by a matching title."""
    by_title = {}
    for s in sessions:
        by_title.setdefault(s["title"], set()).add(s["id"])
    present = set()
    for w in spaces:
        if "tag" not in w:
            w["tag"] = workspace_tag(w["ref"])
        tag = w["tag"]
        present |= {tag} if tag else by_title.get(w["title"], set())
    return present


def reconcile(st, present, busy):
    """A session the loader listed that no longer has a workspace was removed from the sidebar, so it
    is hidden; one that is open again (resumed via Older sessions, say) is not."""
    removed = st["listed"] - present - busy
    st["hidden"] = (st["hidden"] | removed) - present - busy
    st["listed"] = set(present)
    return st


def cached_infos():
    """session_info per transcript, re-read only when a file's size or mtime changes: the zsh hook
    runs on every new cmux shell and reading every transcript takes most of a second."""
    try:
        cache = json.loads(INFO_CACHE.read_text())
    except (OSError, ValueError):
        cache = {}
    fresh, changed = {}, False
    for p in PROJECTS.glob("*/*.jsonl"):
        st = p.stat()
        key, stamp_ = str(p), [st.st_size, st.st_mtime]
        hit = cache.get(key)
        if hit and hit[0] == stamp_:
            fresh[key] = hit
        else:
            fresh[key], changed = [stamp_, session_info(p)], True
    if changed or len(fresh) != len(cache):
        try:
            INFO_CACHE.parent.mkdir(parents=True, exist_ok=True)
            INFO_CACHE.write_text(json.dumps(fresh))
        except OSError:
            pass
    return [info for _, info in fresh.values()]


def latest(n, skip, skip_titles=frozenset()):
    out = []
    for info in sorted(cached_infos(), key=lambda i: i["mtime"], reverse=True):
        if info["id"] in skip:
            continue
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
    st = reconcile(load_state(), present_sessions(workspace_procs(), latest(200, set())), busy)
    hidden = set() if args.include_hidden else st["hidden"]
    if args.dry_run:
        for s in latest(args.n, set(args.skip)):
            mark = "hidden" if s["id"] in hidden else "open" if s["id"] in busy or s["title"] in titles else "load"
            print(f"{mark:6} {s['id'][:8]}  {s['title']}")
        return
    if args.include_open:
        busy, titles = set(), set()
    for s in latest(args.n, set(args.skip) | busy | hidden, titles):
        create_workspace(s)
        st["listed"].add(s["id"])
        st["hidden"].discard(s["id"])
        print(f"+ {s['title']}")
    save_state(st)


def last_active(s):
    # The sidebar can't read transcripts, so it sorts stopped workspaces by this description.
    return "last active " + time.strftime("%Y-%m-%d %H:%M", time.localtime(s["mtime"]))


def stamp(ref, s):
    subprocess.run(["cmux", "workspace-action", "--action", "set-description", "--workspace", ref,
                    "--description", last_active(s)], capture_output=True, check=False)


def create_workspace(s):
    """A workspace tagged with its session; the zsh hook turns its shell into the prompt."""
    subprocess.run(
        ["cmux", "workspace", "create", "--name", s["title"], "--cwd", s["cwd"],
         "--env", f"{TAG}={s['id']}", "--description", last_active(s), "--focus", "false"],
        check=False,
    )


def tidy(args):
    me = shlex.quote(str(Path(__file__).resolve()))
    # Untagged idle workspaces are recreated with the tag, so later restarts repopulate themselves.
    spaces = workspace_procs()
    if args.refresh:
        for w in spaces:
            w["prompt_id"] = waiting_prompt(w)
    sessions, busy = latest(200, set()), busy_ids()
    st = reconcile(load_state(), present_sessions(spaces, sessions), busy)
    if not args.dry_run:
        save_state(st)
        by_id = {s["id"]: s for s in sessions}
        for w in spaces:
            if w.get("tag") in by_id:
                stamp(w["ref"], by_id[w["tag"]])
    plan = plan_tidy(spaces, sessions[:100], busy, refresh=args.refresh)
    for action, w, s in plan:
        print(f"{action:7} {w['ref']:24} {w['title']}")
        if args.dry_run:
            continue
        if action == "prompt":
            subprocess.run(["cmux", "workspace", "close", w["ref"], "--force"], check=False)
            create_workspace(s)
        elif action == "refresh":
            # Replaces whatever the pane runs, so it also clears a command a restore left half-typed.
            subprocess.run(["cmux", "respawn-pane", "--workspace", w["ref"], "--command", f"{me} ask {s['id']}"],
                           check=False)
        elif action == "close":
            subprocess.run(["cmux", "workspace", "close", w["ref"], "--force"], check=False)
    if not plan:
        print("Nothing to tidy.")


def claude_command():
    """cmux's wrapper, which hooks Claude into cmux so the sidebar sees its state. The zsh hook runs
    before cmux puts the wrapper on PATH, so a bare `claude` would skip it."""
    shim = os.environ.get("CMUX_CLAUDE_WRAPPER_SHIM", "")
    return shim if shim and os.access(shim, os.X_OK) else "claude"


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
    while True:
        prompt_once(args.session_id)
        # Claude runs as a child, so quitting it comes back here instead of ending the terminal,
        # which would close the workspace and get the session hidden as "removed".
        claude = claude_command()
        subprocess.run([claude, "--resume", args.session_id],
                       preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))


def prompt_once(session_id):
    s = find(session_id)
    if os.environ.get("CMUX_WORKSPACE_ID"):
        stamp(os.environ["CMUX_WORKSPACE_ID"], s)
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


def hidden(args):
    st = load_state()
    names = {s["id"]: s["title"] for s in latest(500, set())}
    for sid in sorted(st["hidden"]):
        print(f"{sid}  {names.get(sid, '(no transcript)')}")
    if not st["hidden"]:
        print("Nothing hidden.")


def unhide(args):
    st = load_state()
    st["hidden"] = set() if args.all else st["hidden"] - {i for i in st["hidden"] if any(i.startswith(p) for p in args.ids)}
    save_state(st)
    print(f"{len(st['hidden'])} still hidden.")


def title_session(title, sessions, busy):
    """The one session not open elsewhere whose title matches, else None."""
    ids = [s["id"] for s in sessions if s["title"] == title]
    return ids[0] if len(ids) == 1 and ids[0] not in busy else None


def own_title():
    wid = os.environ.get("CMUX_WORKSPACE_ID", "")
    try:
        out = subprocess.run(["cmux", "workspace", "list", "--json"], capture_output=True, text=True, check=False).stdout
        for w in json.loads(out).get("workspaces", []):
            if w.get("id") == wid:
                return w.get("title")
    except (OSError, ValueError, AttributeError):
        pass
    return None


def recorded_session(workspace_id):
    """The Claude session cmux last saw running in this workspace. Workspace ids survive a cmux
    restart, so this finds sessions started by hand, whose workspace has no tag and whose title came
    from Claude and is gone after the restart."""
    try:
        out = subprocess.run(["cmux", "sessions", "list", "--agent", "claude", "--workspace", workspace_id,
                              "--all", "--json"], capture_output=True, text=True, check=False, timeout=5).stdout
        records = json.loads(out).get("sessions", [])
    except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
        return None
    records = [r for r in records if r.get("session_id") and r.get("workspace_id") == workspace_id]
    return max(records, key=lambda r: r.get("updated_at") or "")["session_id"] if records else None


def autostart(args):
    """Print the session this fresh shell should become the prompt for, or exit 1.
    Tagged workspaces use their tag; untagged ones (Older sessions, plain `claude`, or made before
    tagging) use cmux's record of the session last run there, then their title."""
    if not sys.stdin.isatty() or not os.environ.get("CMUX_WORKSPACE_ID"):
        sys.exit(1)
    busy = busy_ids()
    sid = os.environ.get(TAG)
    if sid:
        if sid in busy or not any(PROJECTS.glob(f"*/{sid}.jsonl")):
            sys.exit(1)  # no transcript yet: a brand-new session still starting in this workspace
    else:
        sid = recorded_session(os.environ["CMUX_WORKSPACE_ID"])
        if sid and (sid in busy or not any(PROJECTS.glob(f"*/{sid}.jsonl"))):
            sys.exit(1)
        if not sid:
            title = own_title()
            sid = title and title_session(title, latest(200, set()), busy)
        if not sid:
            sys.exit(1)
    print(sid)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("load")
    lp.add_argument("-n", type=int, default=10)
    lp.add_argument("--skip", nargs="*", default=[])
    lp.add_argument("--include-open", action="store_true", help="also load sessions already open elsewhere")
    lp.add_argument("--dry-run", action="store_true", help="list what would load, marking sessions already open")
    lp.add_argument("--include-hidden", action="store_true", help="also load sessions removed from the list")
    lp.set_defaults(fn=load)
    tp = sub.add_parser("tidy")
    tp.add_argument("--dry-run", action="store_true", help="show what would change")
    tp.add_argument("--refresh", action="store_true", help="also restart prompts already waiting (after a code change)")
    tp.set_defaults(fn=tidy)
    sub.add_parser("autostart").set_defaults(fn=autostart)
    sub.add_parser("hidden").set_defaults(fn=hidden)
    up = sub.add_parser("unhide")
    up.add_argument("ids", nargs="*", default=[], help="session ids or prefixes")
    up.add_argument("--all", action="store_true")
    up.set_defaults(fn=unhide)
    ap_ask = sub.add_parser("ask")
    ap_ask.add_argument("session_id")
    ap_ask.set_defaults(fn=ask)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
