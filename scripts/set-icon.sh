#!/bin/bash
# Put a custom icon on cmux.app in Finder and the Dock, e.g. a Claude icon you have locally (none
# ships with this repo). A cmux update replaces the bundle and the icon with it, so run this again
# after updating. Pass --reset to restore cmux's own.
#   scripts/set-icon.sh [path/to/icon.icns]   default: $CLAUDE_CREW_ICON, else ~/.config/cmux/claude-crew/claude-icon.icns
set -euo pipefail

APP="${CMUX_APP:-/Applications/cmux.app}"

if [ "${1:-}" = "--reset" ]; then
  osascript -l JavaScript -e "ObjC.import('AppKit'); \$.NSWorkspace.sharedWorkspace.setIconForFileOptions(\$(), '$APP', 0)"
else
  ICON="${1:-${CLAUDE_CREW_ICON:-$HOME/.config/cmux/claude-crew/claude-icon.icns}}"
  if [ ! -f "$ICON" ]; then
    echo "No icon at $ICON. Pass the path to an .icns or .png file." >&2
    exit 1
  fi
  osascript -l JavaScript -e "ObjC.import('AppKit'); \$.NSWorkspace.sharedWorkspace.setIconForFileOptions(\$.NSImage.alloc.initWithContentsOfFile('$ICON'), '$APP', 0)"
fi
echo
echo "Done. Quit and reopen cmux for the Dock icon to change."
