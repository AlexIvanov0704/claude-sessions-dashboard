# Claude Sessions Dashboard

[Русская версия](README.ru.md)

A local web page with all your Claude Code sessions: what each one was about, where it ran, when you touched it,
and what you meant to do next. Plus a `csd` CLI and a skill, so Claude can write to the dashboard from any session
("add this to the dashboard comment", "remind me to come back to this session on Monday").

![Dashboard](docs/dashboard-en.png)

## What it does

- **One table of every session** from `~/.claude/projects`: name, folder and git branch, created / updated, number of
  prompts, search across names, descriptions, prompts and comments, filters by folder and category, sorting.
- **"About" line**: your own description, or an AI one-liner written by `claude -p --model haiku` from the whole session
  (in the background, about $0.005 per session, on your own Claude account), or the first prompt as a draft.
- **Rename** any session, **star** the important ones, **archive** the done ones.
- **Categories** with colours.
- **💬 Comments** per session: your notes, or summaries Claude appends with `csd comment add`.
- **⏰ Reminders**: "come back to this session on <date> to do <task>". Due sessions show up in a "Today" block and in a
  daily macOS notification.
- **Open** a session in VS Code (Claude Code extension), in macOS Terminal with `claude --resume`, or copy that command.
- **Open sessions** are marked live, with the name other sessions use to message them (SendMessage).
- **🗑 Delete** a session's files for good (with a confirmation; open sessions can't be deleted).
- **Russian or English** interface, switchable in the header.
- **Everything optional**: AI descriptions, reminders, notifications, comments, categories, delete, live status can each
  be turned off in ⚙ Settings or with `csd config set`. A turned-off feature disappears from the UI and the CLI.

![Settings](docs/settings-ru.png)

## Install

Requirements: macOS (full feature set) or Linux (no autostart, no "Open in Terminal"); Python 3.8+; Claude Code.
Windows is not supported.

In Claude Code:

```
/plugin marketplace add AlexIvanov0704/claude-sessions-dashboard
/plugin install sessions-dashboard@claude-sessions-dashboard
```

Restart Claude Code, then say **"set up the sessions dashboard"** (or run `/sessions-dashboard:setup`).
Claude asks for the language, whether you want AI descriptions, how to open sessions and whether you want reminders,
then installs everything and opens http://127.0.0.1:8765.

Without the plugin system:

```bash
git clone https://github.com/AlexIvanov0704/claude-sessions-dashboard
claude-sessions-dashboard/plugins/sessions-dashboard/scripts/install.sh --lang en
mkdir -p ~/.claude/skills && cp -r claude-sessions-dashboard/plugins/sessions-dashboard/skills/session-dashboard ~/.claude/skills/
```

## Use from a session

Say it in plain words; the `session-dashboard` skill turns it into a `csd` call:

- "add to the dashboard comment: the fix works only for v2"
- "write a summary of this session into the dashboard comment"
- "star this session", "set category Research"
- "remind me to come back to this session on the 20th to re-run the numbers"
- "send a message to session e707c65a" (finds its SendMessage name)

Or call the CLI yourself: `csd -h`.

## Settings

⚙ Settings in the dashboard, or the CLI. Changes apply at once, except the port.

```bash
csd config                                  # all settings
csd config set language ru                  # ru | en
csd config set features.ai_descriptions false
csd config set ai.context "backend developer, payments service"   # helps the AI name things
csd config set open_with terminal           # vscode | terminal | copy
csd config set reminders.notify_hour 10
csd config set summary_style "5–8 lines, conclusion first"         # rules for summaries Claude writes
csd config set port 8800 && csd restart
```

All keys: `csd config keys`. The full table is in [the setup skill](plugins/sessions-dashboard/skills/setup/SKILL.md).

## Where things live

| Path | What |
|------|------|
| `~/.claude/projects/*/<id>.jsonl` | Claude's own session files. Read only, except the 🗑 button |
| `~/.claude-sessions-dashboard/meta.json` | your names, descriptions, categories, comments, reminders, stars, archive |
| `~/.claude-sessions-dashboard/summaries.json` | AI descriptions |
| `~/.claude-sessions-dashboard/config.json` | settings |
| `~/.claude-sessions-dashboard/app/` | installed copy of the code (launchd runs it from here) |
| `~/Library/LaunchAgents/com.claude-sessions.*.plist` | macOS autostart: the server and an hourly reminder check |

The server listens on 127.0.0.1 only and rejects requests from other sites. Nothing leaves your machine except the
AI-description calls, which go through your own `claude` CLI.

## Update and remove

Plugin updates are copied into the installed app at the start of the next Claude session (turn off with
`csd config set auto_update false`). To reinstall by hand, run `scripts/install.sh` again.

Remove: `plugins/sessions-dashboard/scripts/uninstall.sh` keeps your data; add `--purge` to delete it too.
Then `/plugin uninstall sessions-dashboard`.
