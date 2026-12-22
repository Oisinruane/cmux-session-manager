#!/bin/bash
# Give cmux.app the Claude icon in Finder and the Dock. A cmux update replaces the bundle
# and the icon with it, so run this again after updating. Pass --reset to restore cmux's own.
set -euo pipefail

APP="${CMUX_APP:-/Applications/cmux.app}"
ICON="$(cd "$(dirname "$0")" && pwd)/claude-icon.icns"

if [ "${1:-}" = "--reset" ]; then
  osascript -l JavaScript -e "ObjC.import('AppKit'); \$.NSWorkspace.sharedWorkspace.setIconForFileOptions(\$(), '$APP', 0)"
else
  osascript -l JavaScript -e "ObjC.import('AppKit'); \$.NSWorkspace.sharedWorkspace.setIconForFileOptions(\$.NSImage.alloc.initWithContentsOfFile('$ICON'), '$APP', 0)"
fi
echo
echo "Done. Quit and reopen cmux for the Dock icon to change."
