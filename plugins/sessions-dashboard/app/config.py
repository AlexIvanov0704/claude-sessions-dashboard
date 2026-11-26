"""User settings: ~/.claude-sessions-dashboard/config.json.

Every key has a default here; the file stores only what the user changed (plus whatever
was there before). `get`/`set_value` take dotted paths: "features.delete", "ai.model".
"""
import json
import os
import tempfile
from pathlib import Path

DATA_DIR = Path(os.environ.get("CSD_DATA_DIR", Path.home() / ".claude-sessions-dashboard"))
CONFIG_PATH = DATA_DIR / "config.json"

LANGUAGES = ("ru", "en")
OPEN_WITH = ("vscode", "terminal", "copy")

DEFAULTS = {
    "language": "en",                 # UI, CLI and notification language: ru | en
    "port": 8765,                     # needs `csd restart`
    "autostart": True,                # macOS: launchd keeps the server running; needs re-running install.sh
    "auto_update": True,              # copy new plugin versions into the app folder at session start
    "open_with": "vscode",            # "Open" button: vscode | terminal (macOS Terminal + claude --resume) | copy
    "features": {
        "ai_descriptions": True,      # one-line AI summary of each session via `claude -p`
        "reminders": True,            # ⏰ reminders and the "Today" block
        "notifications": True,        # macOS notification for due reminders
        "comments": True,             # 💬 comment per session (also written by `csd comment`)
        "categories": True,           # category column, filter and editor
        "delete": True,               # 🗑 permanent delete of a session's files
        "live_status": True,          # mark open sessions and show their SendMessage name
    },
    "ai": {
        "model": "haiku",             # model alias or id for `claude -p --model`
        "language": "auto",           # language of AI descriptions: auto (= UI language) | ru | en
        "context": "",                # who you are / what your sessions are about, helps the AI pick the object
        "interval_minutes": 10,       # background pass over new sessions
        "idle_minutes": 15,           # skip sessions active in the last N minutes
        "regrow_messages": 3,         # re-describe after N new prompts
        "examples": [],               # style examples; your manual descriptions are used first
    },
    "reminders": {
        "notify_hour": 9,             # local hour from which the daily notification may fire
    },
    "summary_style": "",              # extra rules for session summaries written by Claude (`csd style`)
}

ENUMS = {"language": LANGUAGES, "open_with": OPEN_WITH, "ai.language": ("auto",) + LANGUAGES}
RANGES = {"port": (1024, 65535), "reminders.notify_hour": (0, 23), "ai.interval_minutes": (1, 1440),
          "ai.idle_minutes": (0, 1440), "ai.regrow_messages": (1, 1000)}
RESTART_KEYS = {"port"}


def _merge(base, over):
    out = {}
    for k, v in base.items():
        if isinstance(v, dict):
            out[k] = _merge(v, over.get(k) if isinstance(over.get(k), dict) else {})
        else:
            out[k] = over.get(k, v)
    return out


def load():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            raw = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        raw = {}
    return _merge(DEFAULTS, raw if isinstance(raw, dict) else {})


def save(cfg):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(DATA_DIR), prefix="config.json", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def _default_at(path):
    node = DEFAULTS
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(path)
        node = node[part]
    return node


def get(path, cfg=None):
    node = cfg or load()
    for part in path.split("."):
        node = node[part]
    return node


def coerce(path, value):
    """Turn a CLI string or a JSON value into the type of the default; raise ValueError if invalid."""
    default = _default_at(path)
    if isinstance(default, dict):
        raise ValueError(f"{path} is a group, set one of: {', '.join(default)}")
    if isinstance(default, bool):
        if isinstance(value, bool):
            v = value
        elif str(value).strip().lower() in ("1", "true", "yes", "on", "да"):
            v = True
        elif str(value).strip().lower() in ("0", "false", "no", "off", "нет"):
            v = False
        else:
            raise ValueError(f"{path}: expected true/false")
    elif isinstance(default, int):
        try:
            v = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{path}: expected a number")
        lo, hi = RANGES.get(path, (None, None))
        if lo is not None and not lo <= v <= hi:
            raise ValueError(f"{path}: expected {lo}..{hi}")
    elif isinstance(default, list):
        if isinstance(value, list):
            v = [str(x).strip() for x in value if str(x).strip()]
        else:
            try:
                parsed = json.loads(value)
            except (TypeError, json.JSONDecodeError):
                parsed = [x for x in str(value).split("\n")]
            if not isinstance(parsed, list):
                raise ValueError(f"{path}: expected a JSON list")
            v = [str(x).strip() for x in parsed if str(x).strip()]
    else:
        v = str(value if value is not None else "").strip()
    if path in ENUMS and v not in ENUMS[path]:
        raise ValueError(f"{path}: expected one of {', '.join(ENUMS[path])}")
    return v


def set_values(changes):
    """Apply {dotted_path: value}. Returns (config, keys that need a server restart)."""
    cfg = load()
    coerced = {p: coerce(p, v) for p, v in changes.items()}
    restart = []
    for path, v in coerced.items():
        node = cfg
        parts = path.split(".")
        for part in parts[:-1]:
            node = node[part]
        if node[parts[-1]] != v and path in RESTART_KEYS:
            restart.append(path)
        node[parts[-1]] = v
    save(cfg)
    return cfg, restart


def flat_keys(node=DEFAULTS, prefix=""):
    for k, v in node.items():
        if isinstance(v, dict):
            yield from flat_keys(v, prefix + k + ".")
        else:
            yield prefix + k
