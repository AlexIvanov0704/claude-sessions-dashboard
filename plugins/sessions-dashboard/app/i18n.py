"""Server and CLI strings in Russian and English. The browser UI has its own table in index.html."""
import config

STRINGS = {
    "ru": {
        "me": "я",
        "last_prompt": "Последний запрос: ",
        "delete_open": "Сессия сейчас открыта. Закрой её и повтори.",
        "ai_disabled": "AI-описания выключены в настройках.",
        "open_unsupported": "Этот способ открытия работает только на macOS.",
        "notify_title": "Claude: {n} {sessions} на сегодня",
        "sessions_forms": ("сессия", "сессии", "сессий"),
        "default_categories": ["Разработка", "Исследования", "Автоматизация", "Личное"],
        "empty_text": "csd: пустой текст",
        "no_session": "csd: не знаю id сессии — передай --session <id> (внутри Claude Code он берётся сам)",
        "session_not_found": "csd: сессия '{sid}' не найдена или неоднозначна",
        "not_visible": "Сессия {sid} ещё не видна в дашборде (нет файла или нет запросов).",
        "show": ("id:          {id}\nназвание:    {name}\nпапка:       {cwd}\n"
                 "имя для SendMessage: {peer}\nкатегория:   {category}\nважная:      {starred}\n"
                 "описание:    {description}\nнапоминания: {reminders}\nкомментарий:\n{comment}"),
        "closed": "— (сессия закрыта)",
        "yes": "да", "no": "нет",
        "comment_added": "Добавлено в комментарий сессии в дашборде.",
        "comment_replaced": "Комментарий заменён.",
        "saved": "Сохранено.",
        "bad_date": "csd: дата в формате YYYY-MM-DD",
        "reminder_added": "Напоминание на {date} добавлено.",
        "peer_closed": ("csd: сессия {sid} «{name}» сейчас закрыта — у закрытой сессии нет имени, сообщение отправить нельзя. "
                        "Можно записать ей комментарий: csd --session {sid} comment add -"),
        "peer_none": "csd: открытых сессий по запросу не найдено",
        "peer_me": "  (это текущая сессия)",
        "need_text": "csd: передай текст или '-' для чтения из stdin",
        "feature_off": "csd: функция «{feature}» выключена в настройках (csd config set features.{feature} true)",
        "config_saved": "Настройки сохранены.",
        "restart_needed": "Чтобы применить {keys}, перезапусти сервер: csd restart",
        "restarted": "Сервер перезапущен: {url}",
        "restart_manual": "Автозапуск не настроен: останови сервер (Ctrl+C) и запусти заново: python3 {path}",
        "no_style": "Особых правил для саммари нет (csd config set summary_style \"…\").",
    },
    "en": {
        "me": "me",
        "last_prompt": "Last prompt: ",
        "delete_open": "The session is open right now. Close it and try again.",
        "ai_disabled": "AI descriptions are turned off in settings.",
        "open_unsupported": "This way of opening works on macOS only.",
        "notify_title": "Claude: {n} {sessions} for today",
        "sessions_forms": ("session", "sessions", "sessions"),
        "default_categories": ["Development", "Research", "Automation", "Personal"],
        "empty_text": "csd: empty text",
        "no_session": "csd: unknown session id — pass --session <id> (inside Claude Code it is picked up automatically)",
        "session_not_found": "csd: session '{sid}' not found or ambiguous",
        "not_visible": "Session {sid} is not visible in the dashboard yet (no file or no prompts).",
        "show": ("id:          {id}\nname:        {name}\nfolder:      {cwd}\n"
                 "SendMessage name: {peer}\ncategory:    {category}\nstarred:     {starred}\n"
                 "description: {description}\nreminders:   {reminders}\ncomment:\n{comment}"),
        "closed": "— (session is closed)",
        "yes": "yes", "no": "no",
        "comment_added": "Added to the session comment in the dashboard.",
        "comment_replaced": "Comment replaced.",
        "saved": "Saved.",
        "bad_date": "csd: date must be YYYY-MM-DD",
        "reminder_added": "Reminder for {date} added.",
        "peer_closed": ("csd: session {sid} \"{name}\" is closed — a closed session has no name, so it can't receive messages. "
                        "You can leave it a comment instead: csd --session {sid} comment add -"),
        "peer_none": "csd: no open sessions match",
        "peer_me": "  (this session)",
        "need_text": "csd: pass the text or '-' to read it from stdin",
        "feature_off": "csd: \"{feature}\" is turned off in settings (csd config set features.{feature} true)",
        "config_saved": "Settings saved.",
        "restart_needed": "To apply {keys}, restart the server: csd restart",
        "restarted": "Server restarted: {url}",
        "restart_manual": "Autostart is not set up: stop the server (Ctrl+C) and start it again: python3 {path}",
        "no_style": "No extra summary rules (csd config set summary_style \"…\").",
    },
}


def lang(cfg=None):
    value = (cfg or config.load())["language"]
    return value if value in STRINGS else "en"


def t(key, cfg=None, **kw):
    s = STRINGS[lang(cfg)][key]
    return s.format(**kw) if kw and isinstance(s, str) else s


def plural(n, forms, language):
    """forms = (one, few, many); English uses one / many."""
    one, few, many = forms
    m10, m100 = n % 10, n % 100
    if language != "ru":
        return one if n == 1 else many
    if m10 == 1 and m100 != 11:
        return one
    if 2 <= m10 <= 4 and not 12 <= m100 <= 14:
        return few
    return many
