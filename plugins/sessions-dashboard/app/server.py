"""Local dashboard for Claude Code sessions: http://127.0.0.1:<port> (8765 by default)."""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))
import config  # noqa: E402
import i18n  # noqa: E402
import store  # noqa: E402
import summarize  # noqa: E402

HOST = "127.0.0.1"
PORT = int(os.environ.get("CSD_PORT") or config.load()["port"])
INDEX = APP_DIR / "index.html"
VERSION_FILE = APP_DIR / ".version"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
SESSION_FIELDS = {"name", "description", "category", "archived", "starred"}
BOOL_FIELDS = {"archived", "starred"}
IS_MAC = sys.platform == "darwin"


def summary_loop():
    last = 0.0
    while True:
        cfg = config.load()
        if cfg["features"]["ai_descriptions"] and time.time() - last >= cfg["ai"]["interval_minutes"] * 60:
            last = time.time()
            summarize.run()
        time.sleep(60)


def resume_command(session_id, cwd):
    cmd = f"claude --resume {session_id}"
    return f"cd {shlex.quote(cwd)} && {cmd}" if cwd else cmd


def open_session(mode, session_id, cwd):
    if mode == "vscode":
        uri = f"vscode://anthropic.claude-code/open?session={quote(session_id)}"
        if IS_MAC:
            if cwd and os.path.isdir(cwd):
                subprocess.run(["open", "-a", "Visual Studio Code", cwd], check=False)
                time.sleep(1.5)  # let the folder window take focus before the URI lands
            subprocess.run(["open", uri], check=False)
        else:
            code = shutil.which("code")
            if code and cwd and os.path.isdir(cwd):
                subprocess.run([code, cwd], check=False)
                time.sleep(1.5)
            opener = shutil.which("xdg-open")
            if opener:
                subprocess.run([opener, uri], check=False)
    elif mode == "terminal":
        cmd = resume_command(session_id, cwd if cwd and os.path.isdir(cwd) else "")
        script = cmd.replace("\\", "\\\\").replace('"', '\\"')
        subprocess.run(["osascript", "-e", f'tell application "Terminal" to do script "{script}"',
                        "-e", 'tell application "Terminal" to activate'], check=False)


def public_config(cfg):
    return {**cfg, "_meta": {
        "version": VERSION_FILE.read_text().strip() if VERSION_FILE.exists() else "dev",
        "platform": sys.platform, "port_running": PORT, "data_dir": str(config.DATA_DIR),
    }}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    # ---------------------------------------------------------- helpers
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return {}

    def _parts(self):
        return [p for p in self.path.split("?")[0].split("/") if p]

    def _same_origin(self):
        # Block cross-site pages from driving the local API.
        origin = self.headers.get("Origin")
        return origin is None or origin in (f"http://{HOST}:{PORT}", f"http://localhost:{PORT}")

    def _feature(self, cfg, name):
        if cfg["features"].get(name):
            return True
        self._send(409, {"error": i18n.t("feature_off", cfg, feature=name).replace("csd: ", "")})
        return False

    # ---------------------------------------------------------- routes
    def do_GET(self):
        p = self._parts()
        if not p:
            return self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        if p == ["api", "sessions"]:
            cfg = config.load()
            return self._send(200, {**store.sessions_with_meta(cfg), "summary_status": summarize.status,
                                    "config": public_config(cfg)})
        if p == ["api", "summarize"]:
            return self._send(200, summarize.status)
        if p == ["api", "config"]:
            return self._send(200, public_config(config.load()))
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._same_origin():
            return self._send(403, {"error": "forbidden"})
        p, body, cfg = self._parts(), self._body(), config.load()

        if len(p) == 3 and p[:2] == ["api", "open"]:
            sid = p[2]
            if not store.UUID_RE.match(sid):
                return self._send(400, {"error": "bad id"})
            s = next((x for x in store.scan_sessions() if x["id"] == sid), None)
            if not s:
                return self._send(404, {"error": "session not found"})
            mode = cfg["open_with"]
            if mode == "copy":
                return self._send(200, {"ok": True, "mode": mode, "command": resume_command(sid, s.get("cwd"))})
            if mode == "terminal" and not IS_MAC:
                return self._send(400, {"error": i18n.t("open_unsupported", cfg)})
            threading.Thread(target=open_session, args=(mode, sid, s.get("cwd")), daemon=True).start()
            return self._send(200, {"ok": True, "mode": mode})

        if p and p[:2] == ["api", "summarize"]:
            if not cfg["features"]["ai_descriptions"]:
                return self._send(409, {"error": i18n.t("ai_disabled", cfg)})
            if len(p) == 2:
                return self._send(200, {"started": summarize.start_background()})
            if len(p) == 3 and store.UUID_RE.match(p[2]):
                return self._send(200, {"started": summarize.start_background(ids={p[2]}, force=True)})

        if p == ["api", "categories"]:
            if not self._feature(cfg, "categories"):
                return
            name = (body.get("name") or "").strip()[:40]
            color = body.get("color") if COLOR_RE.match(body.get("color") or "") else "#64748b"
            if not name:
                return self._send(400, {"error": "name required"})
            with store.edit_meta() as meta:
                existing = next((c for c in meta["categories"] if c["name"] == name), None)
                if existing:
                    existing["color"] = color
                else:
                    meta["categories"].append({"name": name, "color": color})
            return self._send(200, {"ok": True})

        if p == ["api", "reminders"]:
            if not self._feature(cfg, "reminders"):
                return
            sid, date = body.get("session_id") or "", body.get("date") or ""
            if not store.UUID_RE.match(sid) or not DATE_RE.match(date):
                return self._send(400, {"error": "session_id and date (YYYY-MM-DD) required"})
            r = {"id": store.new_id(), "session_id": sid, "date": date,
                 "task": (body.get("task") or "").strip()[:500], "done": False, "notified_on": None}
            with store.edit_meta() as meta:
                meta["reminders"].append(r)
            return self._send(200, r)

        self._send(404, {"error": "not found"})

    def do_PATCH(self):
        if not self._same_origin():
            return self._send(403, {"error": "forbidden"})
        p, body = self._parts(), self._body()

        if p == ["api", "config"]:
            changes = body.get("set") if isinstance(body.get("set"), dict) else {}
            try:
                cfg, restart = config.set_values(changes)
            except (KeyError, ValueError) as e:
                return self._send(400, {"error": str(e).strip("'")})
            return self._send(200, {**public_config(cfg), "restart_needed": restart})

        if len(p) == 3 and p[:2] == ["api", "sessions"] and store.UUID_RE.match(p[2]):
            with store.edit_meta() as meta:
                m = meta["sessions"].setdefault(p[2], {})
                for k in SESSION_FIELDS & body.keys():
                    m[k] = bool(body[k]) if k in BOOL_FIELDS else str(body[k] or "").strip()[:2000]
                if "comment" in body:
                    new, base, cur = str(body["comment"] or "").rstrip(), body.get("comment_base"), m.get("comment") or ""
                    if base is not None and base != cur:
                        # The comment changed meanwhile (e.g. a session appended to it).
                        if new.startswith(base):
                            new = (cur.rstrip() + "\n\n" + new[len(base):].strip()).strip()
                        else:
                            return self._send(409, {"error": "conflict", "comment": cur})
                    m["comment"] = new[:50000]
                if not any(m.values()):
                    meta["sessions"].pop(p[2])
                comment = m.get("comment") or ""
            return self._send(200, {"ok": True, "comment": comment})

        if len(p) == 3 and p[:2] == ["api", "reminders"]:
            with store.edit_meta() as meta:
                r = next((x for x in meta["reminders"] if x["id"] == p[2]), None)
                if not r:
                    return self._send(404, {"error": "reminder not found"})
                if "done" in body:
                    r["done"] = bool(body["done"])
                if "task" in body:
                    r["task"] = str(body["task"] or "").strip()[:500]
                if DATE_RE.match(body.get("date") or ""):
                    r["date"], r["notified_on"] = body["date"], None
            return self._send(200, r)

        self._send(404, {"error": "not found"})

    def do_DELETE(self):
        if not self._same_origin():
            return self._send(403, {"error": "forbidden"})
        p, cfg = self._parts(), config.load()
        if len(p) == 3 and p[:2] == ["api", "sessions"]:
            if not self._feature(cfg, "delete"):
                return
            try:
                removed = store.delete_session(p[2])
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except RuntimeError as e:
                return self._send(409, {"error": str(e)})
            return self._send(200, {"ok": True, "removed": removed})
        if len(p) == 3 and p[:2] == ["api", "reminders"]:
            with store.edit_meta() as meta:
                meta["reminders"] = [x for x in meta["reminders"] if x["id"] != p[2]]
            return self._send(200, {"ok": True})
        if len(p) == 3 and p[:2] == ["api", "categories"]:
            name = unquote(p[2])
            with store.edit_meta() as meta:
                meta["categories"] = [c for c in meta["categories"] if c["name"] != name]
                for m in meta["sessions"].values():
                    if m.get("category") == name:
                        m["category"] = ""
            return self._send(200, {"ok": True})
        self._send(404, {"error": "not found"})


if __name__ == "__main__":
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Claude sessions dashboard: http://{HOST}:{PORT}", flush=True)
    if os.environ.get("CSD_NO_SUMMARIES") != "1":
        threading.Thread(target=summary_loop, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
