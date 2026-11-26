"""Daily reminder: one macOS notification for sessions due today (or overdue).

launchd runs it every hour and at login; it fires once a day per reminder, from
`reminders.notify_hour` on, and only if reminders and notifications are turned on.
"""
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import i18n  # noqa: E402
import store  # noqa: E402


def notify(title, message, url):
    tn = shutil.which("terminal-notifier") or next(
        (p for p in ("/opt/homebrew/bin/terminal-notifier", "/usr/local/bin/terminal-notifier") if Path(p).exists()), None)
    if tn:
        subprocess.run([tn, "-title", title, "-message", message, "-open", url,
                        "-group", "claude-sessions", "-sound", "default"], check=False)
    elif sys.platform == "darwin":
        script = f"display notification {applescript_str(message)} with title {applescript_str(title)} sound name \"default\""
        subprocess.run(["osascript", "-e", script], check=False)
    elif shutil.which("notify-send"):
        subprocess.run(["notify-send", title, message], check=False)


def applescript_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    force = "--force" in sys.argv
    cfg = config.load()
    if not force and not (cfg["features"]["reminders"] and cfg["features"]["notifications"]):
        return
    if not force and datetime.now().hour < cfg["reminders"]["notify_hour"]:
        return
    today = date.today().isoformat()
    names = {}
    try:
        names = {s["id"]: s for s in store.sessions_with_meta(cfg)["sessions"]}
    except OSError:
        pass

    with store.edit_meta() as meta:
        due = [r for r in meta["reminders"]
               if not r.get("done") and r["date"] <= today and (force or r.get("notified_on") != today)]
        if not due:
            return
        due.sort(key=lambda r: r["date"])
        lines = []
        for r in due:
            s = names.get(r["session_id"])
            name = (s["name"] or s["auto_name"]) if s else r["session_id"][:8]
            prefix = "⚠︎ " if r["date"] < today else ""
            lines.append(f"{prefix}{name}" + (f" — {r['task']}" if r.get("task") else ""))
            r["notified_on"] = today

    n, lang = len(due), i18n.lang(cfg)
    title = i18n.t("notify_title", cfg, n=n, sessions=i18n.plural(n, i18n.t("sessions_forms", cfg), lang))
    notify(title, "\n".join(lines)[:400], f"http://127.0.0.1:{cfg['port']}")


if __name__ == "__main__":
    main()
