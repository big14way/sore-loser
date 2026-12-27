"""Saving and rewinding a board Sprite, from his own Sprite, with no key.

Fly service grants `sprite.checkpoint` and `sprite.restore` allow exactly this,
on Sprites labelled sl-board. SL_LOCAL=1 swaps in folders and processes so the
game can be tested on a laptop.
"""
import json, os, shutil, signal, subprocess, sys, time, urllib.error, urllib.request

LOCAL = os.environ.get("SL_LOCAL") == "1"


class SpriteError(Exception):
    pass


class Board:
    """A table: one board on one Sprite."""

    def __init__(self, name):
        self.name = name
        self.url = f"http://http--{name}--default.sprite.internal"

    def call(self, path="/", body=None, timeout=6):
        req = urllib.request.Request(self.url + path, headers={"Content-Type": "application/json"},
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise SpriteError(e.read().decode()[:200])
        except (OSError, ValueError) as e:
            raise SpriteError(str(e))

    def run(self, *args):
        r = subprocess.run(["sprite-env", "sprite", *args], capture_output=True, text=True, timeout=30)
        if r.returncode:
            raise SpriteError((r.stderr or r.stdout).strip()[-300:])

    def save(self, checkpoint):
        self.run("checkpoint", self.name, checkpoint)

    def rewind(self, checkpoint):
        """Restore, then wait for the board to come back as a new boot."""
        before = self.call()["boot"]
        started = time.time()
        self.run("restore", self.name, checkpoint)
        while time.time() - started < 20:
            try:
                now = self.call(timeout=1.5)
                if now["boot"] != before:
                    return before, now, round(time.time() - started, 2)
            except SpriteError:
                pass
            time.sleep(0.08)
        raise SpriteError("the board did not come back")


class LocalBoard(Board):
    def __init__(self, name, port):
        self.name, self.port, self.url = name, port, f"http://127.0.0.1:{port}"
        self.root = os.path.join(os.environ.get("SL_TMP", "/tmp/sore-loser"), name)
        shutil.rmtree(self.root, ignore_errors=True)
        os.makedirs(self.root + "/disk")
        self.start()

    def start(self):
        script = os.path.join(os.path.dirname(__file__), "..", "board", "board.py")
        self.proc = subprocess.Popen([sys.executable, script, str(self.port)],
                                     env={**os.environ, "BOARD_DIR": self.root + "/disk"})
        for _ in range(60):
            try:
                return self.call()
            except SpriteError:
                time.sleep(0.05)

    def save(self, checkpoint):
        shutil.copytree(self.root + "/disk", f"{self.root}/{checkpoint}")

    def run(self, what, name, checkpoint):
        assert what == "restore"
        self.proc.send_signal(signal.SIGKILL)
        self.proc.wait()
        shutil.rmtree(self.root + "/disk")
        shutil.copytree(f"{self.root}/{checkpoint}", self.root + "/disk")
        time.sleep(float(os.environ.get("SL_DARK", "1.2")))
        self.start()


def tables():
    if LOCAL:
        base = int(os.environ.get("SL_BOARD_PORT", "8101"))
        return [LocalBoard(f"sl-board-{i + 1}", base + i) for i in range(2)]
    return [Board(n) for n in os.environ.get("SL_BOARDS", "sl-board").split(",")]
