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

HOOK_LINE='[ -f "$HOME/.config/cmux/claude-crew.zsh" ] && source "$HOME/.config/cmux/claude-crew.zsh"'
link "$REPO/shell/claude-crew.zsh" "$CMUX/claude-crew.zsh"
if grep -qF "claude-crew.zsh" "$HOME/.zshrc" 2>/dev/null; then
  echo "~/.zshrc already sources claude-crew.zsh"
else
  answer="n"
  case "${1:-}" in
    --zshrc) answer="y" ;;
    --no-zshrc) ;;
    *) [ -t 0 ] && read -r -p "Add one line to ~/.zshrc so workspaces reopen on their resume prompt? [y/N] " answer ;;
  esac
  if [[ "$answer" =~ ^[Yy] ]]; then
    cp "$HOME/.zshrc" "$HOME/.zshrc.claude-crew.bak" 2>/dev/null || true
    printf '\n# claude-crew: tagged cmux workspaces open on their Claude resume prompt\n%s\n' "$HOOK_LINE" >> "$HOME/.zshrc"
    echo "added hook to ~/.zshrc (backup: ~/.zshrc.claude-crew.bak)"
  else
    echo "skipped ~/.zshrc; to add it later, append:"
    echo "  $HOOK_LINE"
  fi
fi

if command -v cmux >/dev/null 2>&1; then
  cmux sidebar validate claude-crew && cmux sidebar select claude-crew || true
fi

cat <<'EOF'

Launch state: add this to ~/.config/cmux/cmux.json (back it up first), then `cmux reload-config`:
  "terminal": { "autoResumeAgentSessions": false }
Icon (optional): scripts/set-icon.sh path/to/icon.icns
EOF
