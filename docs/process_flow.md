# Process flow

## Loading sessions

```
~/.claude/projects/*/*.jsonl ──► latest(n)          newest first; title = custom > ai > first prompt
                                     │
~/.claude/sessions/<pid>.json ─┐     │
ps (pid alive, `ask <id>`)  ───┼──► skip if open
cmux workspace list (titles) ──┘     │
                                     ▼
                     cmux workspace create --command "claude-sessions.py ask <id>"
                                     │
                                     ▼
              ask: title, last active, recap (newest away_summary)
                     Enter/Space ─► exec claude --resume <id>
                     anything else ─► ignored
```

## Tidy (after a cmux restart)

```
cmux top (processes per workspace) ──► idle shells only
latest sessions + busy ids ──────────► per idle shell, by title:
                                          free session  ─► respawn-pane "… ask <id>"
                                          already open  ─► close (duplicate)
                                          no match      ─► leave
--refresh: panes running exactly "… claude-sessions.py ask <id>" (never one with claude) ─► respawn-pane
```

## Sidebar state

```
data.workspaces()[i].agents ──► newest record per tab ──► per-agent state ──► most urgent wins
                                                                │
   ended                                   ─► off               │  needs > working > your turn > dozing > off
   needs_input                             ─► needs you         │
   working, or a subagent running          ─► working           │
     (claude quiet ≥ 10 min: not working)                       │
   otherwise, quiet < 10 min               ─► your turn         │
   otherwise                               ─► dozing            ▼
                                                     tile: sprite frame (clock tick), caption, colours
```

No agents in a workspace means off; its caption uses the workspace's `latestAt` when cmux has one.

## Relaunch

With `terminal.autoResumeAgentSessions: false`, cmux restores every workspace on relaunch but leaves each Claude session off until you resume it.
