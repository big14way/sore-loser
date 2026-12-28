"""Serves the page, seats people at tables and passes messages to and from him."""
import json, mimetypes, os, queue, re, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import locker, mind, sprites, voice
from game import Game
from lines import script_for

WEB = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web"))
IDLE = 150          # seconds before an abandoned table is given away
GONE = 15           # seconds before a table is free after its player closes the page
ASLEEP = 300        # seconds before an idle page is let go, so his computer can sleep
HELLO = threading.Lock()
TABLES = []         # [board, game or None]


def busy(game):
    if game is None or game.phase == "over":
        return False
    return time.time() - game.touched < (IDLE if game.watchers else GONE)


def seat(player, name):
    with HELLO:
        mine = [t for t in TABLES if t[1] and t[1].player == player]
        free = mine + [t for t in TABLES if not busy(t[1])]
        if not free:
            soonest = min((IDLE if t[1].watchers else GONE) - (time.time() - t[1].touched) for t in TABLES)
            raise BlockingIOError(max(5, int(soonest)))
        table = free[0]
        old = table[1]
        if old:
            with old.lock:               # let his current turn finish first
                old.phase = "over"
                old.tell("left")
        game = table[1] = Game(table[0], player, name)
    with game.lock:
        game.start()
    return game


def find(game_id, token):
    for _, game in TABLES:
        if game and game.id == game_id and game.token == token:
            return game
    raise LookupError("that game is gone")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, code, body, kind="application/json", cache="no-store"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def body(self, limit=4096):
        size = int(self.headers.get("Content-Length") or 0)
        if size > limit:
            self.close_connection = True
            raise ValueError("too big")
        return self.rfile.read(size)

    def do_HEAD(self):
        self.page(urlparse(self.path).path)

    def do_GET(self):
        url = urlparse(self.path)
        ask = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/api/events":
                return self.events(find(ask.get("game"), ask.get("token")))
            if url.path == "/api/room":
                return self.reply(200, {"tables": len(TABLES), "busy": sum(busy(g) for _, g in TABLES),
                                        "voice": bool(voice.gateway()), "mind": bool(mind.gateway()), "locker": bool(locker.gateway())})
            m = re.fullmatch(r"/voice/([0-9a-f]{20})\.mp3", url.path)
            if m:
                return self.sound(m[1])
            self.page(url.path)
        except LookupError as e:
            self.reply(404, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass

    def sound(self, name):
        for _ in range(100):             # it may still be on its way from Deepgram
            if os.path.exists(voice.path(name)):
                with open(voice.path(name), "rb") as f:
                    return self.reply(200, f.read(), "audio/mpeg", "public, max-age=31536000, immutable")
            if not voice.gateway():
                break
            time.sleep(0.1)
        self.reply(404, {"error": "he lost his voice"})

    def page(self, path):
        file = os.path.realpath(os.path.join(WEB, path.lstrip("/") or "index.html"))
        if not file.startswith(WEB + os.sep) or not os.path.isfile(file):
            return self.reply(404, {"error": "not here"})
        with open(file, "rb") as f:
            self.reply(200, f.read(), mimetypes.guess_type(file)[0] or "application/octet-stream", "no-cache")

    def events(self, game):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        q = game.watch()
        try:
            while True:
                try:
                    event = q.get(timeout=15)
                    self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
                    if event["type"] == "left":
                        return
                except queue.Empty:
                    if time.time() - game.touched > ASLEEP:
                        self.wfile.write(b'data: {"type": "left"}\n\n')
                        return
                    self.wfile.write(b": still here\n\n")
                self.wfile.flush()
        finally:
            game.watchers.remove(q)

    def do_POST(self):
        url = urlparse(self.path)
        try:
            if url.path == "/api/listen":
                ask = {k: v[0] for k, v in parse_qs(url.query).items()}
                game = find(ask.get("game"), ask.get("token"))
                heard = voice.listen(self.body(600_000), self.headers.get("Content-Type")) or ""
                return self.reply(200, {"heard": heard[:200], "result": game.hear(heard)})
            ask = json.loads(self.body() or b"{}")
            if not isinstance(ask, dict):
                raise ValueError("bad request")
            if url.path == "/api/sit":
                name = re.sub(r"[^\w .'-]", "", str(ask.get("name", "")))[:16].strip() or "stranger"
                player = str(ask.get("player", ""))
                if not re.fullmatch(r"[\w-]{8,64}", player):
                    raise ValueError("bad player")
                game = seat(player, name)
                return self.reply(200, {"game": game.id, "token": game.token})
            game = find(ask.get("game"), ask.get("token"))
            if url.path == "/api/move":
                game.your_move(ask.get("col"))
            elif url.path == "/api/accuse":
                game.accuse()
            elif url.path == "/api/say":
                return self.reply(200, {"result": game.hear(ask.get("words", ""))})
            else:
                return self.reply(404, {"error": "no such thing"})
            self.reply(200, {"ok": True})
        except BlockingIOError as e:
            self.reply(503, {"error": "every table is taken", "wait": e.args[0]})
        except LookupError as e:
            self.reply(404, {"error": str(e)})
        except (ValueError, TypeError) as e:
            self.reply(409, {"error": str(e)})
        except (sprites.SpriteError, OSError) as e:
            print("request failed:", url.path, e, flush=True)
            self.reply(502, {"error": "his computer is not answering"})

    def log_message(self, *args):
        pass


def main():
    TABLES.extend([b, None] for b in sprites.tables())
    port = int(os.environ.get("PORT", "8080"))
    mind.gateway()                       # find his mind before anyone sits down
    locker.gateway()
    threading.Thread(target=voice.rehearse, args=(script_for(),), daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.daemon_threads = True
    print(f"Sore Loser is waiting on port {port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
