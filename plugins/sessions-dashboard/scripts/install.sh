#!/bin/bash
# Installs or updates the Claude sessions dashboard.
#
#   install.sh [--lang ru|en] [--quiet]
#
# 1. Copies the app to ~/.claude-sessions-dashboard/app (a stable path: the plugin cache
#    path changes with every version, and launchd cannot read ~/Downloads or ~/Documents).
# 2. Creates config.json on first install (language from --lang, else from $LANG).
# 3. Links the `csd` CLI into ~/.local/bin.
# 4. macOS with autostart on: two launchd agents — the server (always on) and an hourly
#    reminder check. Elsewhere: prints how to start the server by hand.
# Safe to re-run; your data (meta.json, summaries.json, config.json) is never touched.
set -euo pipefail

PLUGIN_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DATA="${CSD_DATA_DIR:-$HOME/.claude-sessions-dashboard}"
APP="$DATA/app"
BIN="$HOME/.local/bin"
LABEL="${CSD_LABEL:-com.claude-sessions}"   # launchd label prefix (override only for testing)
LANG_ARG=""
QUIET=0
while [ $# -gt 0 ]; do
  case "$1" in
    --lang) LANG_ARG="${2:-}"; shift 2 ;;
    --quiet) QUIET=1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
say() { [ "$QUIET" = 1 ] || echo "$@"; }

# Python: on macOS prefer the system one, so launchd does not depend on pyenv/conda shims.
if [ -x /usr/bin/python3 ] && [ "$(uname)" = "Darwin" ]; then PY=/usr/bin/python3; else PY="$(command -v python3 || true)"; fi
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then
  echo "Python 3.8+ is required (python3 not found or too old)." >&2; exit 1
fi

mkdir -p "$APP" "$DATA/logs" "$BIN"
cp "$PLUGIN_ROOT"/app/*.py "$PLUGIN_ROOT"/app/index.html "$APP"/
chmod +x "$APP/csd.py"
VERSION="$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$PLUGIN_ROOT/.claude-plugin/plugin.json" 2>/dev/null || echo dev)"
echo "$VERSION" > "$APP/.version"

# First install: write the language so the UI does not start in the wrong one.
if [ ! -f "$DATA/config.json" ]; then
  if [ -z "$LANG_ARG" ]; then case "${LANG:-}" in ru*) LANG_ARG=ru ;; *) LANG_ARG=en ;; esac; fi
  CSD_DATA_DIR="$DATA" "$PY" "$APP/csd.py" config set language "$LANG_ARG" >/dev/null
elif [ -n "$LANG_ARG" ]; then
  CSD_DATA_DIR="$DATA" "$PY" "$APP/csd.py" config set language "$LANG_ARG" >/dev/null
fi

ln -sf "$APP/csd.py" "$BIN/csd"
case ":$PATH:" in *":$BIN:"*) ;; *) say "Note: $BIN is not in PATH. Add it, or call $APP/csd.py directly." ;; esac

cfg() { CSD_DATA_DIR="$DATA" "$PY" "$APP/csd.py" config get "$1"; }
PORT="$(cfg port)"
AUTOSTART="$(cfg autostart)"

if [ "$(uname)" != "Darwin" ]; then
  say "Installed $VERSION. Start the server: $PY $APP/server.py   → http://127.0.0.1:$PORT"
  say "(autostart and notifications are set up on macOS only; use systemd/cron if you want them here)"
  exit 0
fi

AGENTS="$HOME/Library/LaunchAgents"
UIDN=$(id -u)
mkdir -p "$AGENTS"
ENV_XML="<key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin</string>"
[ -n "${CSD_DATA_DIR:-}" ] && ENV_XML="$ENV_XML<key>CSD_DATA_DIR</key><string>$DATA</string>"
ENV_XML="$ENV_XML</dict>"

write_plist() { # label, extra xml
  cat > "$AGENTS/$1.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$1</string>
$2
  $ENV_XML
  <key>StandardOutPath</key><string>$DATA/logs/$1.log</string>
  <key>StandardErrorPath</key><string>$DATA/logs/$1.log</string>
</dict></plist>
EOF
}

unload() { launchctl bootout "gui/$UIDN/$1" 2>/dev/null || true; rm -f "$AGENTS/$1.plist"; }

if [ "$AUTOSTART" != "true" ]; then
  unload $LABEL.server
  unload $LABEL.notify
  say "Installed $VERSION without autostart. Start the server: $PY $APP/server.py   → http://127.0.0.1:$PORT"
  exit 0
fi

write_plist $LABEL.server "  <key>ProgramArguments</key><array><string>$PY</string><string>$APP/server.py</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>"

# Hourly: notify.py itself checks the hour from config and whether reminders/notifications are on.
write_plist $LABEL.notify "  <key>ProgramArguments</key><array><string>$PY</string><string>$APP/notify.py</string></array>
  <key>RunAtLoad</key><true/>
  <key>StartInterval</key><integer>3600</integer>"

for label in $LABEL.server $LABEL.notify; do
  launchctl bootout "gui/$UIDN/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$UIDN" "$AGENTS/$label.plist"
done

say "Installed $VERSION. Dashboard: http://127.0.0.1:$PORT   (data: $DATA)"
