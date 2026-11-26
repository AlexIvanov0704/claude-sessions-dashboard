#!/bin/bash
# SessionStart hook: when the plugin was updated, copy the new version into the installed app
# and restart the server. Does nothing if the dashboard was never installed, the version is
# the same, or "auto_update" is false in config.json. Runs in the background, prints nothing.
DATA="${CSD_DATA_DIR:-$HOME/.claude-sessions-dashboard}"
ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
[ -f "$DATA/app/.version" ] || exit 0
NEW="$(sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$ROOT/.claude-plugin/plugin.json" | head -1)"
[ -n "$NEW" ] && [ "$NEW" != "$(cat "$DATA/app/.version")" ] || exit 0
grep -Eq '"auto_update"[[:space:]]*:[[:space:]]*false' "$DATA/config.json" 2>/dev/null && exit 0
nohup "$ROOT/scripts/install.sh" --quiet >>"$DATA/logs/autosync.log" 2>&1 &
exit 0
