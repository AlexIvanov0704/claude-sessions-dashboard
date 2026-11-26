"""AI one-line descriptions of sessions via headless `claude -p` (Haiku).

Your manual descriptions from meta.json are used as style examples; settings live in config.json ("ai" block).
Results live in ~/.claude-sessions-dashboard/summaries.json.

CLI: python3 summarize.py            # describe new / grown idle sessions
     python3 summarize.py --force ID # re-describe one session
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import store  # noqa: E402

SUMMARIES_PATH = store.DATA_DIR / "summaries.json"
MAX_DIGEST = 9000
WORKERS = 4

_lock = threading.Lock()
status = {"running": False, "done": 0, "total": 0, "errors": 0, "last_error": ""}

PROMPTS = {
    "ru": """Ты составляешь короткие описания рабочих сессий Claude Code для личного дашборда.{context}

Прочитай выжимку сессии и напиши ОДНО предложение по-русски, до 110 символов, о чём сессия по сути: какой объект (проект, приложение, система, тикет) и что с ним делали или выясняли, с какой целью.
Формат: «<объект>: <суть работы>». Если сессия про тикет (например PROJ-123), начни объект с номера тикета: «PROJ-123 <объект>: …». Если в сессии получен ключевой вывод, его можно кратко упомянуть. Термины и названия оставляй как в оригинале. Не пересказывай первый запрос дословно, обобщай всю сессию. Без кавычек, без вступлений, только само описание.

Примеры описаний (повторяй этот стиль):
{examples}

Выжимка сессии:
{digest}""",
    "en": """You write short descriptions of Claude Code work sessions for a personal dashboard.{context}

Read the session digest and write ONE sentence in English, up to 110 characters, saying what the session is really about: the object (project, app, system, ticket) and what was done or investigated with it, and why.
Format: "<object>: <gist of the work>". If the session is about a ticket (for example PROJ-123), start the object with the ticket key: "PROJ-123 <object>: …". If the session reached a key conclusion, you may mention it briefly. Keep terms and names as in the original. Do not restate the first prompt word for word, summarise the whole session. No quotes, no preamble, only the description.

Example descriptions (follow this style):
{examples}

Session digest:
{digest}""",
}
CONTEXT_LINE = {"ru": "\nО пользователе и его работе: {context}", "en": "\nAbout the user and their work: {context}"}
DIGEST_LABELS = {
    "ru": ("Папка проекта", "Авто-заголовок", "Запросы пользователя", "Фрагменты ответов Claude"),
    "en": ("Project folder", "Auto title", "User prompts", "Excerpts of Claude's answers"),
}
FALLBACK_EXAMPLES = {
    "ru": ["Сервис оплаты: поиск причины падения тестов после обновления зависимостей.",
           "Отчёт по продажам за Q3: сборка дашборда и сверка цифр с бухгалтерией."],
    "en": ["Payments service: tracking down why tests fail after the dependency upgrade.",
           "Q3 sales report: building the dashboard and reconciling numbers with finance."],
}


def ai_language(cfg):
    lang = cfg["ai"]["language"]
    return cfg["language"] if lang == "auto" else lang


def load_summaries():
    return store._read_json(SUMMARIES_PATH, {})


def _save_one(sid, entry):
    with _lock, store.meta_lock():
        data = load_summaries()
        data[sid] = entry
        store._atomic_write(SUMMARIES_PATH, data)


def _session_path(sid):
    return next(store.PROJECTS_DIR.glob(f"*/{sid}.jsonl"), None)


def build_digest(session, lang="en"):
    path = _session_path(session["id"])
    prompts, answers = [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"isSidechain":true' in line:
                continue
            is_user, is_asst = '"type":"user"' in line, '"type":"assistant"' in line
            if not (is_user or is_asst):
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg = d.get("message") or {}
            if d.get("type") == "user" and not d.get("isMeta"):
                text = store._human_text(msg)
                if text:
                    prompts.append(text[:500])
            elif d.get("type") == "assistant" and isinstance(msg.get("content"), list):
                text = " ".join(b.get("text", "") for b in msg["content"] if b.get("type") == "text").strip()
                if len(text) > 80:
                    answers.append(re.sub(r"\s+", " ", text)[:700])

    if len(prompts) > 10:
        prompts = prompts[:6] + ["…"] + prompts[-4:]
    if len(answers) > 5:
        answers = answers[:2] + ["…"] + answers[-3:]
    folder, title, asks, replies = DIGEST_LABELS.get(lang, DIGEST_LABELS["en"])
    digest = (
        f"{folder}: {session.get('folder')}\n"
        f"{title}: {session.get('ai_title') or '—'}\n\n"
        f"{asks}:\n" + "\n".join(f"- {p}" for p in prompts) +
        f"\n\n{replies}:\n" + "\n".join(f"- {a}" for a in answers)
    )
    return digest[:MAX_DIGEST]


def _examples(meta, cfg, lang):
    manual = [m["description"] for m in meta["sessions"].values() if m.get("description")]
    chosen = manual[-8:] or cfg["ai"]["examples"] or FALLBACK_EXAMPLES.get(lang, FALLBACK_EXAMPLES["en"])
    return "\n".join(f"- {e}" for e in chosen)


def _claude_bin():
    return shutil.which("claude") or next(
        (p for p in ("/opt/homebrew/bin/claude", "/usr/local/bin/claude", str(Path.home() / ".local/bin/claude"))
         if Path(p).exists()), None)


def build_prompt(session, examples, cfg):
    lang = ai_language(cfg)
    context = cfg["ai"]["context"].strip()
    return PROMPTS.get(lang, PROMPTS["en"]).format(
        context=CONTEXT_LINE[lang if lang in CONTEXT_LINE else "en"].format(context=context) if context else "",
        examples=examples, digest=build_digest(session, lang))


def describe(session, examples, cfg):
    claude = _claude_bin()
    if not claude:
        raise RuntimeError("claude CLI not found")
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE") and k != "CLAUDECODE"}
    prompt = build_prompt(session, examples, cfg)
    r = subprocess.run(
        [claude, "-p", "--model", cfg["ai"]["model"] or "haiku", "--no-session-persistence", "--setting-sources", "",
         "--tools", "", "--strict-mcp-config", "--output-format", "json"],
        input=prompt, capture_output=True, text=True, timeout=180, env=env,
        cwd=str(store.DATA_DIR),
    )
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise RuntimeError((r.stderr or r.stdout or "empty response").strip()[:300])
    if out.get("is_error"):
        raise RuntimeError(str(out.get("result"))[:300])
    text = (out.get("result") or "").strip().splitlines()[0].strip().strip("«»\"' ")
    return text[:220]


def _idle(session, idle_minutes):
    try:
        updated = datetime.fromisoformat(session["updated"].replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return True
    return (datetime.now(timezone.utc) - updated).total_seconds() > idle_minutes * 60


def stale_sessions(sessions, summaries, cfg):
    out = []
    for s in sessions:
        cur = summaries.get(s["id"])
        if cur and s["user_messages"] - cur.get("user_messages", 0) < cfg["ai"]["regrow_messages"]:
            continue
        if _idle(s, cfg["ai"]["idle_minutes"]):
            out.append(s)
    return out


def run(ids=None, force=False):
    """Describe stale sessions (or the given ids). Returns number described."""
    with _lock:
        if status["running"]:
            return 0
        status.update(running=True, done=0, total=0, errors=0, last_error="")
    try:
        cfg = config.load()
        meta = store.load_meta()
        sessions = store.scan_sessions()
        if ids:
            todo = [s for s in sessions if s["id"] in ids]
        else:
            todo = stale_sessions(sessions, load_summaries(), cfg)
        todo = [s for s in todo if force or ids or not meta["sessions"].get(s["id"], {}).get("description")]
        status["total"] = len(todo)
        examples = _examples(meta, cfg, ai_language(cfg))

        def work(s):
            try:
                text = describe(s, examples, cfg)
                if text:
                    _save_one(s["id"], {"text": text, "user_messages": s["user_messages"],
                                        "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            except Exception as e:  # noqa: BLE001 — keep going on per-session failures
                status["errors"] += 1
                status["last_error"] = f"{s['id'][:8]}: {e}"
            finally:
                status["done"] += 1

        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(work, todo))
        return status["done"] - status["errors"]
    finally:
        status["running"] = False


def start_background(ids=None, force=False):
    if status["running"]:
        return False
    threading.Thread(target=run, kwargs={"ids": ids, "force": force}, daemon=True).start()
    return True


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    n = run(ids=set(args) or None, force="--force" in sys.argv)
    print(f"described {n}, errors {status['errors']} {status['last_error']}")
