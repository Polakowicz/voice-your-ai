"""Local connection for the hooks and the window watcher. Only reachable from this PC."""
import hmac
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import paths
from queue_rules import FINAL, MANUAL, Item

MAX_BODY = 2_000_000


def load_token():
    if not paths.TOKEN.exists():
        paths.TOKEN.parent.mkdir(parents=True, exist_ok=True)
        paths.TOKEN.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    return paths.TOKEN.read_text(encoding="utf-8").strip()


def window_event(player, data):
    app, chat = data["app"], data.get("chat")
    if data["event"] == "visible":
        player.open_chat.see(app, chat)
    elif data["event"] == "prompt":
        player.prompt(app, chat)
    elif data["event"] == "reply":
        player.submit(Item(str(data["text"]), app, chat, FINAL))


def make_handler(player, token, messages, show=lambda: None, leave=lambda: None):
    routes = {
        "/claude-code": messages.event,
        "/window": lambda data: window_event(player, data),
        "/speak": lambda data: {"queued": player.submit(Item(str(data["text"]), kind=MANUAL))},
        "/stop": lambda data: player.stop(),
        "/show": lambda data: show(),
        "/quit": lambda data: leave(),
    }

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _allowed(self):
            given = self.headers.get("X-Voice-Token", "").encode("utf-8", "replace")
            if hmac.compare_digest(given, token.encode()):
                return True
            self._reply(403, {"error": "bad token"})
            return False

        def do_GET(self):
            if not self._allowed():
                return
            if self.path != "/status":
                return self._reply(404, {"error": "not found"})
            now = player.snapshot()
            self._reply(200, {"state": now["state"], "waiting": len(now["waiting"]), "engine": now["engine"],
                              "memory": now["memory"], "error": now["error"]})

        def do_POST(self):
            if not self._allowed():
                return
            route = routes.get(self.path)
            if not route:
                return self._reply(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 <= length <= MAX_BODY:
                    return self._reply(413, {"error": "too large"})
                self._reply(200, route(json.loads(self.rfile.read(length) or b"{}")) or {"ok": True})
            except (ValueError, KeyError, AttributeError, TypeError):
                self._reply(400, {"error": "bad request"})

        def log_message(self, *args):
            pass

    return Handler


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows, reuse would allow two copies at once
    daemon_threads = True


def bind(port, handler, patience=0):
    """Open the port, waiting in case a previous copy is still closing. None if it stays taken."""
    give_up = time.monotonic() + patience
    while True:
        try:
            server = Server(("127.0.0.1", port), handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            return server
        except OSError:
            if time.monotonic() > give_up:
                return None
            time.sleep(0.25)
