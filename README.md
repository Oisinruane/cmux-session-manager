# cmux Claude Crew

A [cmux](https://cmux.com) setup for juggling many Claude Code sessions: a sidebar of pixel Claude critters (one tile per workspace, animated by session state) and a loader that opens your recent sessions as workspaces without loading any of them until you say so.

## Quick start

```bash
./install.sh                     # links the sidebars and loader into ~/.config/cmux, selects claude-crew
~/.config/cmux/bin/claude-sessions.py load -n 10 --dry-run   # preview (run inside a cmux tab)
~/.config/cmux/bin/claude-sessions.py load -n 10             # one workspace per session, each waits for Enter/Space to resume
~/.config/cmux/bin/claude-sessions.py tidy                   # after a cmux restart: prompts back into empty workspaces, duplicates closed
~/.config/cmux/bin/claude-sessions.py tidy --refresh         # also restart waiting prompts (after changing the loader)
scripts/set-icon.sh              # optional: Claude icon on cmux.app (re-run after cmux updates)
python3 -m unittest discover -s tests
```

For cmux to reopen with every session off, add `"terminal": { "autoResumeAgentSessions": false }` to `~/.config/cmux/cmux.json` and run `cmux reload-config`.

## Critter states

| State | When | Look |
|---|---|---|
| off | no Claude running in the workspace | grey, still |
| working | mid-turn, or a subagent running | orange, scuttling, `···`, orange border |
| needs you | permission prompt or question | orange, waving, `!`, orange tile |
| your turn | turn finished under 10 min ago | orange, still |
| dozing | your turn, untouched 10+ min | orange, eyes shut, `zZ` |

See [docs/overview.md](docs/overview.md) and [docs/process_flow.md](docs/process_flow.md).
