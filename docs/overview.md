# Overview

cmux is a terminal built for running many coding agents side by side. This project makes it a glanceable switchboard for Claude Code sessions, inspired by an "agent deck" screen of pixel creatures, one per session.

## What's in the folder

| Path | What it is |
|---|---|
| `src/sidebars/claude-crew.js` | The active sidebar: dark tiles, a 12×9 pixel Claude critter per workspace, title and status caption. |
| `src/sidebars/octo-crew.js` | The first version (pixel octopuses in a plain list), kept to switch back to with `cmux sidebar select octo-crew`. |
| `src/bin/claude-sessions.py` | Session loader. `load` makes a workspace per recent session; each runs `ask`, which shows the title, last activity and Claude's latest recap, then resumes only on "y". |
| `install.sh` | Symlinks the above into `~/.config/cmux`, backing up any real files it replaces. |
| `scripts/set-icon.sh`, `scripts/claude-icon.icns` | Puts the Claude icon on `cmux.app` (`--reset` restores it). |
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

## Gotchas

- cmux's socket only accepts processes cmux started (`socketControlMode: cmuxOnly`). Run the loader from a cmux tab.
- Shapes stretch to fill the width they're offered unless pinned with `.fixedSize()`; an unpinned 5 px square once squeezed tile titles to six characters.
- Closing a workspace that's waiting at the Resume prompt needs `cmux workspace close <ref> --force`.
