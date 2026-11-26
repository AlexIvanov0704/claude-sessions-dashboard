#!/bin/bash
# Removes the launchd agents, the installed app and the `csd` link.
# Your data (meta.json, summaries.json, config.json) is kept unless you pass --purge.
set -uo pipefail
DATA="${CSD_DATA_DIR:-$HOME/.claude-sessions-dashboard}"
LABEL="${CSD_LABEL:-com.claude-sessions}"
if [ "$(uname)" = "Darwin" ]; then
  UIDN=$(id -u)
  for label in "$LABEL.server" "$LABEL.notify"; do
    launchctl bootout "gui/$UIDN/$label" 2>/dev/null
    rm -f "$HOME/Library/LaunchAgents/$label.plist"
  done
fi
[ "$(readlink "$HOME/.local/bin/csd" 2>/dev/null)" = "$DATA/app/csd.py" ] && rm -f "$HOME/.local/bin/csd"
rm -rf "$DATA/app"
if [ "${1:-}" = "--purge" ]; then
  rm -rf "$DATA"
  echo "Uninstalled and removed all dashboard data ($DATA). Claude's own session files were not touched."
else
  echo "Uninstalled. Data kept in $DATA (run with --purge to remove it too)."
fi
