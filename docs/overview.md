# Overview

cmux is a terminal built for running many coding agents side by side. This project makes it a glanceable switchboard for Claude Code sessions, inspired by an "agent deck" screen of pixel creatures, one per session.

## What's in the folder

| Path | What it is |
|---|---|
| `src/sidebars/claude-crew.js` | The active sidebar: dark tiles, a 12×9 pixel Claude critter per workspace, title and status caption. |
| `src/sidebars/octo-crew.js` | The first version (pixel octopuses in a plain list), kept to switch back to with `cmux sidebar select octo-crew`. |
| `src/bin/claude-sessions.py` | Session loader. `load` makes a workspace per recent session; each runs `ask`, which shows the title, last activity and Claude's latest recap, then waits for Enter or Space to resume (no other key, Ctrl-C included, does anything; close the workspace to drop it). `tidy` repairs workspaces after a cmux restart. |
| `install.sh` | Symlinks the above into `~/.config/cmux`, backing up any real files it replaces. |
| `scripts/set-icon.sh` | Puts an icon you supply on `cmux.app` (`--reset` restores it). No icon is bundled: the Claude logo is Anthropic's. |
| `tests/` | Unit tests for the loader (stdlib `unittest`). |

## Design decisions

- **Sidebar runtime limits.** cmux sidebars are JS run in JavaScriptCore with no filesystem, network or timers, re-rendered about once a second. Animation is therefore ~1 fps, driven by `data.clock()`. The critter is drawn from 3 px rectangles.
- **cmux agent-status quirks** (from reading [s4ff0x/cmux-sidebar](https://github.com/s4ff0x/cmux-sidebar); ideas reimplemented, not copied, as that project is GPL-3.0):
  - Claude Code sends no Stop hook when a turn is interrupted, so cmux leaves it at `working`. A Claude record quiet for 10 min is treated as waiting on you (dozing).
  - A tab keeps every agent record it ever hosted; only the newest per tab counts.
- **Finding open sessions** (idea from [bboe/reclaude](https://github.com/bboe/reclaude), BSD-2): every live Claude process writes `~/.claude/sessions/<pid>.json` with its `sessionId`; the pid is checked with `ps`. Background Claude shows in `ps` as `claude bg-spare`, so the name match is looser than reclaude's. Sessions waiting at an `ask` prompt, or whose title matches an existing workspace, are skipped too.
- **Recap.** Claude Code writes a `system`/`away_summary` record when you come back to a session; the newest one is shown in the Resume prompt.
- **No context %.** cmux doesn't expose context usage to sidebars, so working tiles show elapsed time instead.
- **Icon.** cmux's own `appIcon` setting only offers automatic/light/dark. The Finder custom icon adds an `Icon\r` file to the bundle: normal `codesign --verify` and Gatekeeper still pass, `--strict` does not, and a cmux update removes it.

- **Theme.** Sidebars can't read cmux's light/dark setting, so neutrals are the adaptive `primary`/`secondary` tokens or `#7F7F7F` at low opacity (darker on light, lighter on dark), the trick cmux's own card template uses. Orange works on both.
- **Untagged workspaces after a restart.** Workspace ids survive a restart and cmux records which Claude session ran in each (`cmux sessions list --workspace <id>`), so the hook can resume a session started with plain `claude`. Order: tag, then cmux's record, then a unique title match.
- **Self-populating workspaces.** Each loader workspace carries `CLAUDE_CREW_SESSION=<id>` as cmux workspace env, which cmux re-applies to every shell it recreates. The zsh hook (`shell/claude-crew.zsh`) runs `autostart`, which says yes only in a tagged workspace whose session isn't open anywhere, and then `exec`s the prompt.
- **Untagged workspaces** (made by Older sessions, or before tagging) fall back to their title: if it matches exactly one closed session, the hook prompts for that one.
- **Quitting Claude returns to the prompt.** `ask` runs Claude as a child rather than replacing itself, so `/exit` doesn't end the terminal (which would close the workspace and hide the session). It resumes through cmux's `claude` wrapper (`$CMUX_CLAUDE_WRAPPER_SHIM`); a bare `claude` skips cmux's hooks and the tile never leaves "off".
- **New session** picks the session id in the sidebar (`claude --session-id <uuid>`) so the workspace is tagged from birth.
- **Transcript cache.** `~/.config/cmux/claude-crew/session-info.json` keeps parsed titles and recaps keyed by file size and mtime, so the hook costs about 0.1 s per new shell.
- **Hidden list.** `~/.config/cmux/claude-crew/state.json` records the sessions the loader listed. A listed session with no workspace any more (by tag, else title) was removed in the sidebar, so it becomes hidden; one that's open again is unhidden.
- **Stale states after relaunch.** cmux restores agent records with their old status but without a `pid`; only live records carry one, so pid-less records count as off.
- **Recency.** Stopped workspaces have no usable activity time in sidebar data, so the loader stamps the description `last active YYYY-MM-DD HH:MM` (transcript mtime) on create, in `tidy`, and when the prompt opens.

## Gotchas

- cmux's socket only accepts processes cmux started (`socketControlMode: cmuxOnly`). Run the loader from a cmux tab.
- Shapes stretch to fill the width they're offered unless pinned with `.fixedSize()`; an unpinned 5 px square once squeezed tile titles to six characters.
- Closing a workspace that's waiting at the Resume prompt needs `cmux workspace close <ref> --force`.
- On restart cmux restores workspaces as plain shells and does not re-run a non-agent command until you approve it (approvals are HMAC-signed into `terminal.resumeCommands`, so they can't be scripted). Sometimes the command is left typed but not run at the prompt. `tidy` respawns each idle shell whose title matches a session not open elsewhere with `ask <id>` (`cmux respawn-pane`, which also discards a half-typed command), closes idle shells that duplicate a running session, and leaves the rest alone. `--refresh` also respawns prompts already waiting.
- Never pick panes to respawn by grepping process command lines loosely: on 2026-12-22 a one-off loop matched its own `python3 -c` (its code contained `ask`) and respawned the pane running this Claude session, killing it. `tidy` only respawns a pane whose process is exactly `<python> …/claude-sessions.py ask <id>`, and never one with a `claude` process.
- The recap is printed as one unbroken line so the terminal wraps it to the pane; hard-wrapping at a fixed width double-wrapped in narrow panes and put newlines into copied text.
