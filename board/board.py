"""The board. One four-in-a-row game kept in a file on this Sprite's disk.

It knows the rules and nothing about cheating. When its Sprite is restored to an
older checkpoint, the file goes back with it, and so does the game.
"""
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

HERE = os.environ.get("BOARD_DIR", "/home/sprite/game")
FILE = os.path.join(HERE, "game.json")
COLS, ROWS = 7, 6
LOCK = Lock()
STARTED = time.time()


def boot_id():
    try:
        kernel = open("/proc/sys/kernel/random/boot_id").read().strip()[:8]
    except OSError:
        kernel = "local"
    return f"{kernel}-{int(STARTED * 1000) % 10**8:08d}"


BOOT = boot_id()


def load():
    try:
        with open(FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"game": None, "moves": []}


def save(state):
    os.makedirs(HERE, exist_ok=True)
    tmp = FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, FILE)


def grid(moves):
    g = [[None] * ROWS for _ in range(COLS)]
    for m in moves:
        if m["col"] is None:
            continue
        g[m["col"]][g[m["col"]].index(None)] = m["who"]
    return g


def winner(moves):
    g = grid(moves)
    for c in range(COLS):
        for r in range(ROWS):
            who = g[c][r]
            if not who:
                continue
            for dc, dr in ((1, 0), (0, 1), (1, 1), (1, -1)):
                line = [(c + dc * i, r + dr * i) for i in range(4)]
                if all(0 <= x < COLS and 0 <= y < ROWS and g[x][y] == who for x, y in line):
                    return who, line
    return None, None


def view(state):
    who, line = winner(state["moves"])
    return {**state, "winner": who, "line": line, "boot": BOOT,
            "full": all(all(c) for c in grid(state["moves"]))}


def add_move(state, who, col):
    moves = state["moves"]
    if winner(moves)[0]:
        raise ValueError("the game is over")
    if who not in ("you", "him"):
        raise ValueError("who is that?")
    turn = "him" if moves and moves[-1]["who"] == "you" else "you"
    if who != turn:
        raise ValueError("not your turn")
    if col is not None and not (isinstance(col, int) and 0 <= col < COLS and None in grid(moves)[col]):
        raise ValueError("that column is full")
    moves.append({"who": who, "col": col, "at": round(time.time(), 3)})


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        with LOCK:
            self.reply(200, view(load()))

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        with LOCK:
            state = load()
            try:
                if self.path == "/new":
                    state = {"game": body["game"], "moves": []}
                elif self.path == "/move":
                    if state["game"] != body["game"]:
                        raise ValueError("wrong game")
                    add_move(state, body["who"], body["col"])
                elif self.path == "/replay":  # the referee puts the true game back
                    state = {"game": body["game"], "moves": body["moves"]}
                else:
                    return self.reply(404, {"error": "no such thing"})
            except (ValueError, KeyError) as e:
                return self.reply(409, {"error": str(e)})
            save(state)
            self.reply(200, view(state))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
