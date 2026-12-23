# cmux Claude Crew

> An unofficial community project. Not affiliated with or endorsed by Anthropic or Manaflow. "Claude" and "Claude Code" are Anthropic's trademarks.

A [cmux](https://cmux.com) setup for juggling many Claude Code sessions: a sidebar of pixel Claude critters (one tile per workspace, animated by session state) and a loader that opens your recent sessions as workspaces without loading any of them until you say so.

## Quick start

```bash
./install.sh                     # links the sidebars and loader into ~/.config/cmux, selects claude-crew, asks about ~/.zshrc
~/.config/cmux/bin/claude-sessions.py load -n 10 --dry-run   # preview (run inside a cmux tab)
~/.config/cmux/bin/claude-sessions.py load -n 10             # one workspace per session, each waits for Enter/Space to resume
~/.config/cmux/bin/claude-sessions.py tidy                   # one-off: tag old workspaces so they repopulate; closes duplicates
~/.config/cmux/bin/claude-sessions.py hidden                 # sessions you removed from the list (kept out of `load`)
~/.config/cmux/bin/claude-sessions.py unhide <id> | --all
~/.config/cmux/bin/claude-sessions.py tidy --refresh         # also restart waiting prompts (after changing the loader)
scripts/set-icon.sh my-icon.icns  # optional: your own icon on cmux.app (none is bundled; re-run after cmux updates)
python3 -m unittest discover -s tests
```

`install.sh` offers to add one line to `~/.zshrc` (backup: `~/.zshrc.claude-crew.bak`; `--zshrc` / `--no-zshrc` skip the question) sourcing `shell/claude-crew.zsh`: in a workspace tagged `CLAUDE_CREW_SESSION=<id>`, a fresh shell becomes that session's resume prompt unless the session is already open. cmux re-applies workspace env on restart, so every workspace repopulates itself (unvisited ones on first visit).

For cmux to reopen with every session off, add `"terminal": { "autoResumeAgentSessions": false }` to `~/.config/cmux/cmux.json` and run `cmux reload-config`.

## Critter states

| State | When | Look |
|---|---|---|
| off | no Claude running in the workspace | grey, still |
| working | mid-turn, or a subagent running | orange, scuttling, `···`, orange border |
| needs you | permission prompt or question | orange, waving, `!`, orange tile |
| your turn | turn finished under 10 min ago | orange, still |
| dozing | your turn, untouched 10+ min | orange, eyes shut, `zZ` |

## Sidebar controls

- **+ New session** opens a workspace running `claude`; **Older sessions** opens one running `claude --resume` (the picker).
- Tiles are sorted most recently used first (live activity, or the workspace's `last active …` description that the loader keeps current), so they aren't draggable.
- **Right-click a tile → Remove from list** closes the workspace (force). The transcript in `~/.claude/projects` is kept, so the session can be resumed later; on an active tile the item reads "Stop session and remove from list". The loader notices the workspace is gone and hides the session, so `load` won't bring it back (`unhide` or `load --include-hidden` to undo; reopening it via Older sessions unhides it).

See [docs/overview.md](docs/overview.md) and [docs/process_flow.md](docs/process_flow.md).

## Versions

Releases are tagged `vX.Y.Z` (semantic versioning) and logged in [CHANGELOG.md](CHANGELOG.md).

## Licence

MIT, see [LICENSE](LICENSE).
