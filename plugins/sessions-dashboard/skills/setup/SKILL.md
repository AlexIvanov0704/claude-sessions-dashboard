---
name: setup
description: >
  Installs, configures, updates or removes the Claude sessions dashboard of the sessions-dashboard plugin.
  Use when the user asks to "install / set up the sessions dashboard", "turn off AI descriptions", "switch the
  dashboard to English / Russian", "change the dashboard port", "open sessions in Terminal instead of VS Code",
  "turn off reminders / notifications / the delete button", "dashboard is not opening", "uninstall the dashboard";
  in Russian: «установи дашборд сессий», «выключи AI-описания», «переключи дашборд на русский», «смени порт
  дашборда», «дашборд не открывается», «удали дашборд».
---

# Sessions dashboard: setup and settings

Plugin files are in `${CLAUDE_PLUGIN_ROOT}`. The installed copy lives in `~/.claude-sessions-dashboard/app`,
user data next to it: `meta.json` (names, comments, categories, reminders), `summaries.json` (AI descriptions),
`config.json` (settings). Claude's own session files in `~/.claude/projects` are only read, except for the
dashboard's delete button.

Talk to the user in their language. Run commands yourself; ask only for the choices below.

## Install

1. Check the platform: `uname`. macOS gets everything. Linux: the server and `csd` work, but autostart and
   the "Open in Terminal" mode do not; say so. Windows is not supported (file locking uses `fcntl`).
2. If `~/.claude/skills/session-dashboard/` exists, it is an older personal copy of this plugin's skill.
   Tell the user and offer to rename it to `session-dashboard.bak`, so the two skills do not compete.
   Do not delete it without a yes.
3. Ask, in one round (multiple-choice where possible), with the default first:
   - interface language: Russian / English;
   - AI one-line descriptions of sessions: on / off. They run `claude -p --model haiku` on the user's own
     account, about $0.005 per session, in the background every 10 minutes. If on, ask for one line about
     their work (it goes into `ai.context` and helps the AI name the object of each session);
   - the "Open" button: VS Code with the Claude Code extension / macOS Terminal with `claude --resume` /
     just copy the `claude --resume` command;
   - reminders with a daily notification: on (at 9:00 or another hour) / off.
   Everything else stays on; mention that any feature can be turned off later in ⚙ Settings.
4. Install: `"${CLAUDE_PLUGIN_ROOT}/scripts/install.sh" --lang <ru|en>`.
5. Apply the answers with `csd config set` (if `csd` is not in PATH yet, use
   `python3 ~/.claude-sessions-dashboard/app/csd.py`):
   ```bash
   csd config set features.ai_descriptions true|false
   csd config set ai.context - <<'EOF'
   <their line>
   EOF
   csd config set open_with vscode|terminal|copy
   csd config set features.reminders true|false
   csd config set features.notifications true|false
   csd config set reminders.notify_hour 9
   ```
6. Open the dashboard: `csd open`. Tell the user the address, that it starts with the Mac, and that from any
   session they can say "add to the dashboard comment …" or "remind me to come back to this session on …".
   For clickable notifications suggest `brew install terminal-notifier` (optional).

## Change settings

Settings apply immediately, both from ⚙ Settings in the dashboard and from the CLI:

```bash
csd config                    # everything
csd config keys               # all keys
csd config set <key> <value>  # e.g. language en, features.delete false, ai.model sonnet
```

| Key | Values | Note |
|-----|--------|------|
| `language` | `ru`, `en` | UI, CLI and notifications |
| `open_with` | `vscode`, `terminal`, `copy` | `terminal` is macOS only |
| `features.ai_descriptions` | true/false | background `claude -p` descriptions |
| `features.reminders`, `features.notifications` | true/false | notifications are macOS (or `notify-send` on Linux) |
| `features.comments`, `features.categories`, `features.delete`, `features.live_status` | true/false | hide the feature in the UI and CLI |
| `ai.model`, `ai.language`, `ai.context`, `ai.interval_minutes`, `ai.examples` | | description model, language (`auto` = UI), hint, frequency, style examples |
| `reminders.notify_hour` | 0–23 | the daily notification fires from this hour |
| `summary_style` | text | rules Claude follows when writing summaries (`csd style`) |
| `port` | 1024–65535 | then `csd restart` |
| `autostart` | true/false | then re-run `install.sh` |
| `auto_update` | true/false | copy new plugin versions into the app at session start |

## Update, troubleshoot, remove

- After a plugin update the SessionStart hook copies the new version and restarts the server automatically.
  To force it: `"${CLAUDE_PLUGIN_ROOT}/scripts/install.sh"`.
- Not opening: `launchctl print gui/$(id -u)/com.claude-sessions.server | head -20` and
  `tail -50 ~/.claude-sessions-dashboard/logs/com.claude-sessions.server.log`. A busy port shows as
  "Address already in use": pick another with `csd config set port 8800 && csd restart`.
- AI descriptions fail: the error is in the tooltip next to the "✨ Describe new" button; check that
  `claude -p "hi"` works in a terminal.
- Remove: `"${CLAUDE_PLUGIN_ROOT}/scripts/uninstall.sh"` keeps the data; `--purge` deletes it too.
  Ask before `--purge`.
