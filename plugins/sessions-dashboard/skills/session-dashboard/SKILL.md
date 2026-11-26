---
name: session-dashboard
description: >
  Writes to the user's local Claude sessions dashboard (http://127.0.0.1:8765 by default) through the `csd` CLI:
  a comment or a summary for the current session, the "about" description, name, category, star, a reminder
  to come back to the session; also finds the SendMessage name of another open session. Use when the user says
  "add to the dashboard comment …", "put a summary in the dashboard", "note this in the session", "star this
  session", "set category …", "remind me to come back to this session on the 20th", "update the session
  description", "what does the dashboard say about this session", "message session <id>"; in Russian:
  «запиши в комментарий дашборда», «занеси в дашборд», «собери саммари и положи в комментарий», «отметь сессию
  важной», «поставь категорию», «напомни вернуться к этой сессии 20-го», «обнови описание сессии», «напиши сессии …».
---

# Sessions dashboard: writing from a session

`csd` writes straight to `~/.claude-sessions-dashboard/meta.json`, so the server does not need to be running:
an open dashboard picks the change up within a minute or when its tab is focused.
`csd` takes the current session id from `$CLAUDE_CODE_SESSION_ID`, so you never pass it.
For another session use `--session <id or its first 8 characters>`.

If `csd` is not found, run `python3 ~/.claude-sessions-dashboard/app/csd.py` with the same arguments.
If that file does not exist either, the dashboard is not installed: offer the `setup` skill of this plugin.

## Commands

```bash
csd show                                   # what the dashboard knows about the session
csd comment add - <<'EOF'                  # APPEND a dated entry (the default way)
text
EOF
csd comment set - <<'EOF' … EOF             # replace the whole comment — only when asked explicitly
csd set --description "…"                  # "about" line (manual, wins over the AI one)
csd set --name "…"
csd set --category "Research"              # list: csd categories (a new name creates a category)
csd set --star | --unstar
csd remind 2026-09-20 "what to come back for"
csd style                                  # the user's extra rules for summaries
```

Always pass text through `-` and a heredoc with `'EOF'`: quotes, `$` and line breaks survive.

If a command answers that a feature is turned off (comments, reminders, categories), tell the user and name the
setting (`csd config set features.<name> true` or ⚙ Settings in the dashboard). Do not turn it on yourself.

## Messaging another session by id or name

SendMessage addresses sessions by their name (for example `payments-tests-fix`), not by UUID.
If the user gave an id (full or first 8 characters), a name or a description, look up the name first:

```bash
csd peer e707c65a          # → <name>\t<id>\t<status>\t<title>
```

Then send `SendMessage({to: "<name>", message: "…"})`. If several sessions match, ask which one.
A closed session has no name and cannot receive messages: offer to leave the text in its comment
(`csd --session <id> comment add -`). Names change after a restart, so look them up every time.

## How to handle requests

- **Language.** Write comments, summaries and descriptions in the language the user writes to you in.
- **"Add to the comment …"** — write the user's text as is, do not rewrite it: `csd comment add -`.
- **"Put a summary in the comment"** — first run `csd style` and follow those rules if there are any.
  Without rules, write 5–12 lines about the whole session:
  ```
  Summary: <object and task in one line>
  • Done: …
  • Findings / decisions: …
  • Open questions / next steps: …
  • Artifacts: file paths, links to tickets, PRs, docs
  ```
  Keep it for the user, who will read it later without the conversation: no filler, concrete names and numbers.
- **"About" description** — one sentence up to ~110 characters, "<object>: <gist of the work>",
  e.g. "Payments service: tracking down why tests fail after the dependency upgrade."
- **Reminder dates** go as YYYY-MM-DD; if no year is given, take the nearest future date.
- After writing, confirm briefly what was written and where. Do not repeat the whole text.
