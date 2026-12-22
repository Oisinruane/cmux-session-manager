#!/bin/bash
# Link the sidebars and session loader into ~/.config/cmux so this repo stays the source of truth.
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
CMUX="$HOME/.config/cmux"
BACKUP="$CMUX/backup-$(date +%Y%m%d-%H%M%S)"

link() {
  local src="$1" dest="$2"
  mkdir -p "$(dirname "$dest")"
  if [ -e "$dest" ] && [ ! -L "$dest" ]; then
    mkdir -p "$BACKUP"
    mv "$dest" "$BACKUP/"
    echo "backed up $dest -> $BACKUP/"
  fi
  ln -sfn "$src" "$dest"
  echo "linked $dest"
}

link "$REPO/src/sidebars/claude-crew.js" "$CMUX/sidebars/claude-crew.js"
link "$REPO/src/sidebars/octo-crew.js" "$CMUX/sidebars/octo-crew.js"
link "$REPO/src/bin/claude-sessions.py" "$CMUX/bin/claude-sessions.py"
chmod +x "$REPO/src/bin/claude-sessions.py"

if command -v cmux >/dev/null 2>&1; then
  cmux sidebar validate claude-crew && cmux sidebar select claude-crew || true
fi

cat <<'EOF'

Launch state: add this to ~/.config/cmux/cmux.json (back it up first), then `cmux reload-config`:
  "terminal": { "autoResumeAgentSessions": false }
Icon: scripts/set-icon.sh
EOF
