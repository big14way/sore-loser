"""One game against him: his turns, his cheating, and the referee who can prove it."""
import json, os, queue, random, secrets, threading, time

import engine, voice
from lines import Script, script_for
from sprites import SpriteError

MAX_CHEATS = 3
STRIKES = 2
FAST = os.environ.get("SL_FAST") == "1"
DATA = os.environ.get("SL_DATA") or ("/tmp/sore-loser-data" if os.environ.get("SL_LOCAL") == "1" else "/home/sprite/data")
MEMORY = threading.Lock()


def pause(seconds):
    time.sleep(0 if FAST else seconds)


def memories(update=None):
    """What he remembers about people. It lives on his disk, which never rewinds."""
    with MEMORY:
        file = DATA + "/grudges.json"
        try:
            book = json.load(open(file))
        except (OSError, ValueError):
            book = {}
        if update:
            update(book)
            os.makedirs(DATA, exist_ok=True)
            with open(file + ".tmp", "w") as f:
                json.dump(book, f)
            os.replace(file + ".tmp", file)
        return book


class Game:
    def __init__(self, board, player, name, rng=random):
        self.id, self.token = secrets.token_hex(4), secrets.token_hex(12)
        self.board, self.player, self.name, self.rng = board, player, name, rng
        self.script = Script(name)
        self.lock = threading.RLock()
        self.watchers = []
        self.moves = []          # what the board says
        self.truth = []          # what really happened; only the referee uses it
        self.saves = []          # his save files: checkpoint, how many moves were on the board
        self.pending = None      # the cheat you could catch right now
        self.cheats, self.missed, self.false = [], [], 0
        self.strikes = 0
        self.phase = "you"       # you | him | dark | over
        self.result = None
        self.line = None
        self.touched = time.time()
        self.boot = None
        self.last_line = None

    # --- telling the page -------------------------------------------------
    def snapshot(self):
        return {"game": self.id, "table": self.board.name, "name": self.name, "phase": self.phase,
                "moves": [{"who": m["who"], "col": m["col"]} for m in self.moves],
                "strikes": self.strikes, "result": self.result, "line": self.line}

    def tell(self, event, **data):
        for q in list(self.watchers):
            q.put({"type": event, **data})

    def show(self):
        self.tell("state", **self.snapshot())

    def say(self, kind):
        line = self.script.pick(kind)
        self.last_line = {**line, "voice": voice.key(line["text"])}
        threading.Thread(target=voice.speak, args=(line["text"],), daemon=True).start()
        self.tell("say", **self.last_line)

    def watch(self):
        q = queue.Queue()
        self.watchers.append(q)
        q.put({"type": "state", **self.snapshot()})
        if self.last_line:
            q.put({"type": "say", **self.last_line})
        return q

    # --- the game ---------------------------------------------------------
    def take(self, view):
        self.moves, self.line, self.boot = view["moves"], view["line"], view["boot"]
        return view

    def start(self):
        self.take(self.board.call("/new", {"game": self.id}))
        me = memories().get(self.player)
        if not me:
            kind = "hello_new"
        else:
            kind = {"you": "hello_won", "caught": "hello_caught", "him": "hello_lost"}.get(me["last"], "hello_lost")
            if me["last"] == "him" and me.get("last_missed"):
                kind = "hello_missed"
        self.show()
        threading.Thread(target=self.greet, args=(kind,), daemon=True).start()

    def greet(self, kind):
        self.say(kind)
        voice.rehearse(script_for(self.name))

    def place(self, who, col):
        view = self.take(self.board.call("/move", {"game": self.id, "who": who, "col": col}))
        self.truth.append(self.moves[-1])
        return view

    def your_move(self, col):
        with self.lock:
            if self.phase != "you":
                raise ValueError("wait for him")
            if col not in engine.Position(self.moves).legal():
                raise ValueError("that column is full")
            self.slip_away()
            view = self.place("you", col)
            self.touched = time.time()
            self.phase = "him"
            self.show()
        threading.Thread(target=self.guard, args=(self.his_turn, view), daemon=True).start()

    def slip_away(self):
        """You played on without calling it out, so he keeps that one."""
        if self.pending:
            self.missed.append(self.pending)
            self.pending = None
            self.sniggers = True
            self.keep_truth()

    def guard(self, step, *args):
        with self.lock:
            try:
                step(*args)
            except (SpriteError, ValueError, OSError) as e:
                print("turn failed:", self.id, e, flush=True)
                self.recover()

    def recover(self):
        """If anything breaks, the referee puts the true game back."""
        try:
            self.pending = None
            self.saves.clear()  # older saves no longer match, so no cheating until he saves again
            view = self.referee()
            if view["winner"] or view["full"]:
                return self.finish(view)
            if self.moves and self.moves[-1]["who"] == "you":
                view = self.place("him", engine.choose(self.moves))
                if view["winner"] or view["full"]:
                    return self.finish(view)
            self.phase = "you"
        except SpriteError as e:
            print("could not recover:", self.id, e, flush=True)
            self.phase, self.result = "over", {"who": "nobody", "why": "broken"}
        self.show()

    def wants_to_cheat(self, how):
        yours = sum(m["who"] == "you" and m["col"] is not None for m in self.moves)
        if not self.saves or len(self.cheats) >= MAX_CHEATS or yours < 2:
            return False
        if how == "win":
            return True
        if not self.cheats:                       # the first one always comes early
            return bool(how) or yours >= 3
        since = yours - self.cheats[-1]["your_move"]
        return how == "threat" and since >= 2 and self.rng.random() < 0.7

    def his_turn(self, view):
        how = engine.how_good(self.moves)
        if self.wants_to_cheat(how):
            return self.cheat(how)
        if view["winner"] or view["full"]:
            return self.finish(view)
        sniggers, self.sniggers = getattr(self, "sniggers", False), False
        if sniggers:
            self.say("got_away")
        elif how == "threat":
            self.say("worried")
        elif self.rng.random() < 0.45:
            self.say("think")
        self.save_first()
        pause(0.9)
        view = self.place("him", engine.choose(self.moves))
        if view["winner"] or view["full"]:
            return self.finish(view)
        if self.cheats and not sniggers and self.rng.random() < 0.18:
            self.bluff()
        self.phase = "you"
        self.show()

    def save_first(self):
        """He saves before each of his turns, like anyone who hates losing."""
        self.saved = getattr(self, "saved", 0) + 1
        name = f"{self.id}-{self.saved}"
        self.board.save(name)
        self.saves.append({"id": name, "at": time.time(), "moves": len(self.moves)})

    def bluff(self):
        """A real flicker with nothing behind it."""
        self.phase = "dark"
        self.show()
        pause(1.5)
        self.say("bluff")

    def cheat(self, how):
        save = self.saves[-1]
        before = list(self.moves)
        if how == "win":
            self.show()
            pause(1.0)
        else:
            self.say("worried")
            pause(1.1)
        self.phase = "dark"
        self.show()
        at = time.time()
        old_boot, view, seconds = self.board.rewind(save["id"])
        self.take(view)
        gone = before[len(view["moves"]):]
        if len(gone) != 2:
            raise SpriteError(f"expected two moves gone, got {len(gone)}")
        old = gone[0]["col"]
        # He has seen your answer, so he tries his turn again somewhere better.
        view = self.take(self.board.call("/move", {"game": self.id, "who": "him",
                         "col": engine.choose(self.moves, depth=5, slack=0, avoid=old)}))
        self.pending = {
            "how": how, "your_move": sum(m["who"] == "you" and m["col"] is not None for m in before),
            "checkpoint": save["id"], "saved_at": save["at"], "restored_at": at, "seconds": seconds,
            "boot_before": old_boot, "boot_after": view["boot"], "disk_before": len(before), "disk_after": len(before) - 2,
            "your_disc": gone[1], "his_first": gone[0], "his_second": self.moves[-1]}
        self.cheats.append(self.pending)
        # The save stays: it is still the board just before this turn, so he can go back to it again.
        if view["winner"] or view["full"]:
            return self.finish(view)
        self.phase = "you"
        self.show()
        self.say("excuse_win" if how == "win" else "excuse")

    def referee(self):
        """Put the board back to what really happened."""
        return self.take(self.board.call("/replay", {"game": self.id, "moves": self.truth}))

    def accuse(self):
        with self.lock:
            if self.phase != "you":
                raise ValueError("wait until it is your turn")
            self.touched = time.time()
            if self.pending:
                proof, self.pending = self.pending, None
                self.strikes += 1
                view = self.referee()
                self.tell("proof", proof=proof, strikes=self.strikes)
                if self.strikes >= STRIKES:
                    self.say("caught_2")
                    return self.finish(view, caught=True)
                self.say("caught_1")
                self.phase = "him"
                self.show()
                threading.Thread(target=self.guard, args=(self.after_proof, view), daemon=True).start()
            else:
                self.false += 1
                self.say("false")
                view = self.place("you", None)
                self.phase = "him"
                self.show()
                threading.Thread(target=self.guard, args=(self.free_turn, view), daemon=True).start()

    def after_proof(self, view):
        if view["winner"] or view["full"]:
            return self.finish(view)
        pause(4)
        self.save_first()
        view = self.place("him", engine.choose(self.moves))
        if view["winner"] or view["full"]:
            return self.finish(view)
        self.phase = "you"
        self.show()

    def free_turn(self, view):
        pause(2.5)
        self.save_first()
        view = self.place("him", engine.choose(self.moves))
        if view["winner"] or view["full"]:
            return self.finish(view)
        self.phase = "you"
        self.show()

    def keep_truth(self):
        """Once a cheat stands, the crooked board becomes the game."""
        self.truth = list(self.moves)

    def finish(self, view, caught=False):
        if self.pending:  # he won with a rewind you had no turn left to call out
            self.missed.append(self.pending)
            self.pending = None
            self.keep_truth()
        if caught:
            who, why = "you", "caught"
        elif view["winner"]:
            who, why = view["winner"], "four"
        else:
            who, why = "nobody", "draw"
        self.phase = "over"
        self.result = {"who": who, "why": why, "missed": self.missed, "caught": self.strikes, "false": self.false}
        self.show()
        if not caught:
            self.say({"you": "you_win", "nobody": "draw"}.get(who, "he_wins_dirty" if self.missed else "he_wins"))

        def remember(book):
            me = book.setdefault(self.player, {"games": 0, "you": 0, "him": 0, "caught": 0, "missed": 0})
            me["games"] += 1
            me["caught"] += self.strikes
            me["missed"] += len(self.missed)
            if who in ("you", "him"):
                me[who] += 1
            me.update(name=self.name, last="caught" if why == "caught" else who, last_missed=len(self.missed))
        memories(remember)
