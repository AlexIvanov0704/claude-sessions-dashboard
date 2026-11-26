"""Shared storage for the dashboard: session scanning and user metadata (meta.json)."""
import fcntl
import json
import os
import re
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import config  # noqa: E402
import i18n  # noqa: E402

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
PROJECTS_DIR = CLAUDE_DIR / "projects"
DATA_DIR = config.DATA_DIR
META_PATH = DATA_DIR / "meta.json"
CACHE_PATH = DATA_DIR / "cache.json"
LOCK_PATH = DATA_DIR / ".lock"

CACHE_VERSION = 2
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
TS_RE = re.compile(r'"timestamp":"([^"]+)"')
NOISE_RE = re.compile(
    r"<(ide_opened_file|ide_selection|system-reminder|command-name|command-message|command-args|"
    r"local-command-stdout|local-command-stderr|local-command-caveat)>.*?</\1>",
    re.S,
)

CATEGORY_COLORS = ["#2563eb", "#059669", "#9333ea", "#d97706"]
DEFAULT_META = {"sessions": {}, "categories": [], "reminders": []}


def _initial_meta():
    names = i18n.t("default_categories")
    return {"sessions": {}, "reminders": [],
            "categories": [{"name": n, "color": c} for n, c in zip(names, CATEGORY_COLORS)]}


def _ensure_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _atomic_write(path, obj):
    _ensure_dir()
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


@contextmanager
def meta_lock():
    """Exclusive lock across processes (server + notify)."""
    _ensure_dir()
    with open(LOCK_PATH, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def load_meta():
    meta = _read_json(META_PATH, None)
    if meta is None:
        meta = _initial_meta()
    for k, v in DEFAULT_META.items():
        meta.setdefault(k, json.loads(json.dumps(v)))
    return meta


def save_meta(meta):
    _atomic_write(META_PATH, meta)


@contextmanager
def edit_meta():
    with meta_lock():
        meta = load_meta()
        yield meta
        save_meta(meta)


def new_id():
    return uuid.uuid4().hex[:12]


# ---------------------------------------------------------------- scanning

def _human_text(msg):
    content = msg.get("content")
    if isinstance(content, str):
        parts = [content]
    elif isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return ""
        parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
    else:
        return ""
    text = NOISE_RE.sub("", "\n".join(parts)).strip()
    if text.startswith("Caveat:") or text.startswith("[Request interrupted"):
        return ""
    return re.sub(r"\s+", " ", text)


def parse_session(path):
    info = {
        "id": path.stem,
        "cwd": None,
        "created": None,
        "updated": None,
        "ai_title": None,
        "custom_title": None,
        "first_prompt": None,
        "last_prompt": None,
        "user_messages": 0,
        "assistant_messages": 0,
        "git_branch": None,
        "entrypoint": None,
    }
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = TS_RE.search(line, 0, 400) or (TS_RE.search(line) if '"timestamp"' in line else None)
            if m:
                ts = m.group(1)
                if info["created"] is None:
                    info["created"] = ts
                info["updated"] = ts
            if '"type":"assistant"' in line and '"isSidechain":false' in line:
                info["assistant_messages"] += 1
                continue
            if not ('"type":"user"' in line or '"type":"ai-title"' in line
                    or '"type":"last-prompt"' in line or '"type":"custom-title"' in line):
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = d.get("type")
            if t == "ai-title":
                info["ai_title"] = d.get("aiTitle") or info["ai_title"]
            elif t == "custom-title":
                info["custom_title"] = d.get("customTitle") or info["custom_title"]
            elif t == "last-prompt":
                info["last_prompt"] = d.get("lastPrompt") or info["last_prompt"]
            elif t == "user" and not d.get("isSidechain") and not d.get("isMeta"):
                info["cwd"] = info["cwd"] or d.get("cwd")
                info["git_branch"] = d.get("gitBranch") or info["git_branch"]
                info["entrypoint"] = info["entrypoint"] or d.get("entrypoint")
                text = _human_text(d.get("message") or {})
                if text:
                    info["user_messages"] += 1
                    if info["first_prompt"] is None:
                        info["first_prompt"] = text[:1000]
    if info["updated"] is None:
        info["updated"] = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    return info


def scan_sessions():
    """Parse every top-level session file, reusing cached results for unchanged files."""
    cache = _read_json(CACHE_PATH, {})
    if cache.get("version") != CACHE_VERSION:
        cache = {"version": CACHE_VERSION, "files": {}}
    files = cache["files"]
    seen, changed, sessions = set(), False, []
    for path in PROJECTS_DIR.glob("*/*.jsonl"):
        if not UUID_RE.match(path.stem):
            continue
        key = str(path)
        seen.add(key)
        st = path.stat()
        entry = files.get(key)
        if not entry or entry["mtime"] != st.st_mtime or entry["size"] != st.st_size:
            try:
                entry = {"mtime": st.st_mtime, "size": st.st_size, "info": parse_session(path)}
            except OSError:
                continue
            files[key] = entry
            changed = True
        sessions.append(entry["info"])
    for key in list(files):
        if key not in seen:
            del files[key]
            changed = True
    if changed:
        _atomic_write(CACHE_PATH, cache)
    return [s for s in sessions if s["user_messages"] > 0]


def live_session_ids():
    """Sessions whose Claude process is still running: {session_id: {name, status, pid}}.

    `name` is the peer name other sessions use with SendMessage (e.g. "payments-tests-fix").
    It exists only while the session is open and may change after a restart.
    """
    live = {}
    for f in (CLAUDE_DIR / "sessions").glob("*.json"):
        d = _read_json(f, {})
        try:
            os.kill(int(d.get("pid")), 0)
        except (TypeError, ValueError, ProcessLookupError):
            continue
        except PermissionError:
            pass
        if d.get("sessionId"):
            live[d["sessionId"]] = {"name": d.get("name") or "", "status": d.get("status") or "", "pid": d.get("pid")}
    return live


def delete_session(sid):
    """Permanently delete a session's files and dashboard data. Returns removed paths."""
    if not UUID_RE.match(sid):
        raise ValueError("bad id")
    if sid in live_session_ids():
        raise RuntimeError(i18n.t("delete_open"))
    targets = list(PROJECTS_DIR.glob(f"*/{sid}.jsonl")) + list(PROJECTS_DIR.glob(f"*/{sid}"))
    targets += [CLAUDE_DIR / "file-history" / sid, CLAUDE_DIR / "session-env" / sid]
    removed = []
    for p in targets:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
            removed.append(str(p))
        elif p.exists():
            p.unlink()
            removed.append(str(p))
    with edit_meta() as meta:
        meta["sessions"].pop(sid, None)
        meta["reminders"] = [r for r in meta["reminders"] if r["session_id"] != sid]
    with meta_lock():
        summaries_path = DATA_DIR / "summaries.json"
        summaries = _read_json(summaries_path, {})
        if summaries.pop(sid, None) is not None:
            _atomic_write(summaries_path, summaries)
    return removed


def comment_entry(text, by):
    stamp = datetime.now().strftime("%d.%m.%Y %H:%M")
    return f"[{stamp} · {by}]\n{text.strip()}"


def append_comment(sid, text, by):
    with edit_meta() as meta:
        m = meta["sessions"].setdefault(sid, {})
        m["comment"] = ((m.get("comment") or "").rstrip() + "\n\n" + comment_entry(text, by)).strip()
        return m["comment"]


def auto_name(s):
    if s.get("custom_title"):
        return s["custom_title"]
    if s.get("ai_title"):
        return s["ai_title"]
    fp = s.get("first_prompt") or ""
    return (fp[:60] + "…") if len(fp) > 60 else (fp or s["id"][:8])


def auto_description(s, last_label):
    fp = s.get("first_prompt") or ""
    lp = s.get("last_prompt") or ""
    desc = fp[:220] + ("…" if len(fp) > 220 else "")
    if lp and not fp.startswith(lp[:60].rstrip("…")):
        desc += "\n" + last_label + lp[:160] + ("…" if len(lp) > 160 else "")
    return desc


def sessions_with_meta(cfg=None):
    cfg = cfg or config.load()
    last_label = i18n.t("last_prompt", cfg)
    meta = load_meta()
    summaries = _read_json(DATA_DIR / "summaries.json", {})
    out = []
    for s in scan_sessions():
        m = meta["sessions"].get(s["id"], {})
        ai = summaries.get(s["id"]) or {}
        cwd = s.get("cwd") or ""
        out.append({
            **s,
            "folder": os.path.basename(cwd.rstrip("/")) or "—",
            "auto_name": auto_name(s),
            "auto_description": auto_description(s, last_label),
            "ai_description": ai.get("text") or "",
            "name": m.get("name") or "",
            "description": m.get("description") or "",
            "category": m.get("category") or "",
            "archived": bool(m.get("archived")),
            "starred": bool(m.get("starred")),
            "comment": m.get("comment") or "",
        })
    live = live_session_ids() if cfg["features"]["live_status"] else {}
    for s in out:
        peer = live.get(s["id"]) or {}
        s["live"] = bool(peer)
        s["peer_name"] = peer.get("name", "")
        s["peer_status"] = peer.get("status", "")
    out.sort(key=lambda x: x["updated"] or "", reverse=True)
    return {"sessions": out, "categories": meta["categories"], "reminders": meta["reminders"]}
