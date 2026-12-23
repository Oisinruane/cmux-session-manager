# Changelog

Every release is tagged `vMAJOR.MINOR.PATCH` and gets an entry here, newest first. This is the
project's build log: what changed, and why when it isn't obvious.

- **MAJOR**: a change that breaks an existing setup (install layout, cmux settings, hook contract)
- **MINOR**: a new feature or state
- **PATCH**: a bug fix or small tweak

## [1.1.0] - 2026-12-23

### Added
- Light theme: the sidebar follows cmux's light or dark appearance. Neutrals are adaptive tokens or
  mid-grey at low opacity, because sidebars can't read the appearance setting; orange is unchanged.
- `CHANGELOG.md` and version tags for every release so far.

### Fixed
- A session started with plain `claude` (or from before tagging) came back as an empty shell after
  a cmux restart, because its workspace had no tag and its Claude-set title was gone. Workspace ids
  survive a restart, so the hook now asks cmux which Claude session last ran in the workspace
  (`cmux sessions list --workspace`) before falling back to the title.

## [1.0.0] - 2026-12-22

First public release, at github.com/Oisinruane/cmux-session-manager.

### Changed
- New session starts in the selected workspace's folder instead of a fixed path.
- `set-icon.sh` takes an icon path; the Claude logo is Anthropic's, so none is bundled.
- `install.sh` asks before editing `~/.zshrc` (`--zshrc` / `--no-zshrc`).

### Added
- MIT licence and an "unofficial" note in the README.

## [0.3.0] - 2026-12-22

### Added
- Self-populating workspaces: each carries `CLAUDE_CREW_SESSION=<id>`, and a zsh hook turns a fresh
  shell into that session's resume prompt after a cmux restart.
- Hidden list: sessions removed from the sidebar stay out of `load` until reopened or unhidden.
- Tiles sorted by last use, from live activity or a `last active` stamp in the workspace description.
- New session and Older sessions buttons, and right-click Remove from list.

### Fixed
- Restored agent records without a pid showed stale states; they now count as off.
- Resuming now runs through cmux's `claude` wrapper, so tile states update.
- Quitting Claude returns to the resume prompt instead of closing the workspace.

## [0.2.0] - 2026-12-22

### Added
- Press Enter or Space to resume, with no way to fall through to an empty shell.
- `tidy`: put prompts back into empty workspaces and close duplicates.

### Fixed
- Recaps printed as one unbroken line, so copying them no longer picks up newlines.
- Strict prompt matching, after a loose match restarted the session running the script.

## [0.1.0] - 2026-12-22

### Added
- `claude-crew` sidebar: a dark tile per workspace with a pixel Claude critter in five states (off,
  working, needs you, your turn, dozing).
- Session loader: recent sessions open as workspaces waiting at a resume prompt with Claude's recap.
- cmux setup: auto-resume off at launch, optional app icon.
