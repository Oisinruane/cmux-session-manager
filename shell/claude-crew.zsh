# claude-crew: in a cmux workspace that belongs to a Claude session (tagged CLAUDE_CREW_SESSION, or
# titled like exactly one session), a fresh shell becomes that session's resume prompt unless the
# session is already open elsewhere. Sourced from ~/.zshrc.
if [[ -o interactive && -n "$CMUX_WORKSPACE_ID" ]]; then
  if _crew_sid="$("$HOME/.config/cmux/bin/claude-sessions.py" autostart)"; then
    exec "$HOME/.config/cmux/bin/claude-sessions.py" ask "$_crew_sid"
  fi
  unset _crew_sid
fi
