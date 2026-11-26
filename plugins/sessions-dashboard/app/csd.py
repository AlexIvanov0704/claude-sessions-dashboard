#!/usr/bin/env python3
"""csd — write to the Claude sessions dashboard from a Claude Code session (or a shell).

The session defaults to $CLAUDE_CODE_SESSION_ID, so inside a session no id is needed.
Text arguments may be "-" to read from stdin (use it for long, multi-line text).

  csd show                               # what the dashboard knows about this session
  csd comment add "text"                 # append a dated entry to the comment
  csd comment add - <<'EOF' … EOF         # same, from stdin
  csd comment set "text"                 # replace the whole comment
  csd set --description "…" --name "…" --category "…" --star / --unstar
  csd remind 2026-09-20 "what to come back for"
  csd categories                         # list categories
  csd peer [id|prefix|text]              # SendMessage name of an open session
  csd style                              # extra rules for session summaries (from settings)

Settings and server:
  csd config                             # show all settings
  csd config get features.delete
  csd config set language en             # ru | en
  csd config set features.ai_descriptions false
  csd restart                            # restart the server (needed after changing the port)
  csd open                               # open the dashboard in the browser
Global: --session <id>
"""
import argparse
import json
import os
import re
import subprocess
import sys
import webbrowser
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))
import config  # noqa: E402
import i18n  # noqa: E402
import store  # noqa: E402

SERVER_LABEL = os.environ.get("CSD_LABEL", "com.claude-sessions") + ".server"


def read_text(value):
    text = sys.stdin.read() if value == "-" else value
    text = (text or "").strip()
    if not text:
        sys.exit(i18n.t("empty_text"))
    return text


def require(feature):
    if not config.load()["features"][feature]:
        sys.exit(i18n.t("feature_off", feature=feature))


def resolve_session(arg):
    sid = arg or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not sid:
        sys.exit(i18n.t("no_session"))
    if not store.UUID_RE.match(sid):
        # allow a unique id prefix, as shown in the dashboard
        matches = [s["id"] for s in store.scan_sessions() if s["id"].startswith(sid)]
        if len(matches) != 1:
            sys.exit(i18n.t("session_not_found", sid=sid))
        sid = matches[0]
    return sid


def cmd_show(sid, _):
    data = store.sessions_with_meta()
    s = next((x for x in data["sessions"] if x["id"] == sid), None)
    if not s:
        print(i18n.t("not_visible", sid=sid))
        print(json.dumps(store.load_meta()["sessions"].get(sid, {}), ensure_ascii=False, indent=1))
        return
    rems = [r for r in data["reminders"] if r["session_id"] == sid and not r["done"]]
    print(i18n.t("show", id=s["id"], name=s["name"] or s["auto_name"], cwd=s["cwd"],
                 peer=s["peer_name"] or i18n.t("closed"), category=s["category"] or "—",
                 starred=i18n.t("yes") if s["starred"] else i18n.t("no"),
                 description=s["description"] or s["ai_description"] or "—",
                 reminders="; ".join(f"{r['date']} {r['task']}" for r in rems) or "—",
                 comment=s["comment"] or "—"))


def cmd_comment(sid, a):
    require("comments")
    if a.action == "add":
        store.append_comment(sid, read_text(a.text), a.by or default_author())
        print(i18n.t("comment_added"))
    elif a.action == "set":
        text = "" if a.text == "" else read_text(a.text)
        with store.edit_meta() as meta:
            meta["sessions"].setdefault(sid, {})["comment"] = text
        print(i18n.t("comment_replaced"))
    else:
        print(store.load_meta()["sessions"].get(sid, {}).get("comment") or "—")


def cmd_set(sid, a):
    if a.category is not None:
        require("categories")
    with store.edit_meta() as meta:
        m = meta["sessions"].setdefault(sid, {})
        if a.name is not None:
            m["name"] = read_text(a.name)
        if a.description is not None:
            m["description"] = read_text(a.description)
        if a.category is not None:
            m["category"] = a.category.strip()
            if m["category"] and not any(c["name"] == m["category"] for c in meta["categories"]):
                meta["categories"].append({"name": m["category"], "color": "#64748b"})
        if a.star:
            m["starred"] = True
        if a.unstar:
            m["starred"] = False
    print(i18n.t("saved"))


def cmd_remind(sid, a):
    require("reminders")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", a.date):
        sys.exit(i18n.t("bad_date"))
    task = read_text(a.task) if a.task else ""
    with store.edit_meta() as meta:
        meta["reminders"].append({"id": store.new_id(), "session_id": sid, "date": a.date,
                                  "task": task, "done": False, "notified_on": None})
    print(i18n.t("reminder_added", date=a.date))


def cmd_peer(a):
    """Resolve open sessions to their SendMessage names by id / id prefix / name / description."""
    data = store.sessions_with_meta()
    q = (a.query or "").strip().lower()
    rows = [s for s in data["sessions"] if s["live"]]
    if q:
        rows = [s for s in rows if s["id"].startswith(q) or q in " ".join(
            [s["peer_name"], s["name"], s["auto_name"], s["description"], s["ai_description"], s["folder"]]).lower()]
    me = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not rows:
        closed = [s for s in data["sessions"] if q and s["id"].startswith(q)]
        if closed:
            sys.exit(i18n.t("peer_closed", sid=closed[0]["id"][:8], name=closed[0]["name"] or closed[0]["auto_name"]))
        sys.exit(i18n.t("peer_none"))
    for s in rows:
        mark = i18n.t("peer_me") if s["id"] == me else ""
        print(f"{s['peer_name']}\t{s['id']}\t{s['peer_status']}\t{s['name'] or s['auto_name']}{mark}")


def cmd_config(a):
    if a.action in (None, "show"):
        print(json.dumps(config.load(), ensure_ascii=False, indent=2))
    elif a.action == "keys":
        print("\n".join(config.flat_keys()))
    elif a.action == "get":
        try:
            value = config.get(a.key)
        except KeyError:
            sys.exit(f"csd: unknown key {a.key}")
        print(json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value)
    elif a.action == "set":
        if a.key is None or a.value is None:
            sys.exit("csd config set <key> <value>")
        value = read_text(a.value) if a.value == "-" else a.value
        try:
            _, restart = config.set_values({a.key: value})
        except KeyError:
            sys.exit(f"csd: unknown key {a.key} (csd config keys)")
        except ValueError as e:
            sys.exit(f"csd: {e}")
        print(i18n.t("config_saved"))
        if restart:
            print(i18n.t("restart_needed", keys=", ".join(restart)))


def cmd_restart(_):
    cfg = config.load()
    url = f"http://127.0.0.1:{cfg['port']}"
    if sys.platform == "darwin":
        r = subprocess.run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{SERVER_LABEL}"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            print(i18n.t("restarted", url=url))
            return
    print(i18n.t("restart_manual", path=APP_DIR / "server.py"))


def cmd_open(_):
    url = f"http://127.0.0.1:{config.load()['port']}"
    webbrowser.open(url)
    print(url)


def cmd_style(_):
    print(config.load()["summary_style"].strip() or i18n.t("no_style"))


def cmd_categories(_):
    for c in store.load_meta()["categories"]:
        print(c["name"])


def default_author():
    return "Claude" if os.environ.get("CLAUDECODE") else i18n.t("me")


def main():
    p = argparse.ArgumentParser(prog="csd", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--session")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    c = sub.add_parser("comment")
    c.add_argument("action", choices=["add", "set", "show"])
    c.add_argument("text", nargs="?", default=None)
    c.add_argument("--by")
    s = sub.add_parser("set")
    s.add_argument("--name")
    s.add_argument("--description")
    s.add_argument("--category")
    s.add_argument("--star", action="store_true")
    s.add_argument("--unstar", action="store_true")
    r = sub.add_parser("remind")
    r.add_argument("date")
    r.add_argument("task", nargs="?")
    sub.add_parser("categories")
    pe = sub.add_parser("peer")
    pe.add_argument("query", nargs="?")
    cf = sub.add_parser("config")
    cf.add_argument("action", nargs="?", choices=["show", "keys", "get", "set"])
    cf.add_argument("key", nargs="?")
    cf.add_argument("value", nargs="?")
    sub.add_parser("restart")
    sub.add_parser("open")
    sub.add_parser("style")
    a = p.parse_args()

    no_session = {"categories": cmd_categories, "peer": cmd_peer, "config": cmd_config,
                  "restart": cmd_restart, "open": cmd_open, "style": cmd_style}
    if a.cmd in no_session:
        return no_session[a.cmd](a)
    if a.cmd == "comment" and a.action in ("add", "set") and a.text is None:
        sys.exit(i18n.t("need_text"))
    sid = resolve_session(a.session)
    {"show": cmd_show, "comment": cmd_comment, "set": cmd_set, "remind": cmd_remind}[a.cmd](sid, a)


if __name__ == "__main__":
    main()
