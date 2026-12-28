"""One game against him: his turns, his cheating, and the referee who can prove it."""
import json, os, queue, random, re, secrets, threading, time
from concurrent.futures import ThreadPoolExecutor

import engine, locker, mind, voice
from lines import Script, script_for
from sprites import SpriteError

MAX_CHEATS = 3
STRIKES = 2
FAST = os.environ.get("SL_FAST") == "1"
DATA = os.environ.get("SL_DATA") or ("/tmp/sore-loser-data" if os.environ.get("SL_LOCAL") == "1" else "/home/sprite/data")
MEMORY = threading.Lock()
THINKING = ThreadPoolExecutor(8)
TALKS = 15                  # times you can talk to him in one game
ACCUSED = re.compile(r"\b(you|you're|you are|he|he's)\b[^.?!]{0,20}\bcheat(ed|er|ing|s)?\b|^\W*cheat(er|ing)?\b", re.I)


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
        self.missed_now = False  # you have just let one go
        self.phase = "you"       # you | him | dark | over
        self.result = None
        self.line = None
        self.touched = time.time()
        self.boot = None
        self.last_line = None
        self.said = []           # the last few things said across the table
        self.talks, self.answering = 0, False
        self.case = None         # the last receipt filed in the evidence locker
        self.studied = []        # what he has read in his old cases: number, failed excuse, link
        self.memory = None       # what he remembers about you from before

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

    def failed(self):
        """Excuses that got him caught, from the evidence locker."""
        return [c["excuse"] for c in self.studied]

    def study(self):
        """He reads his old cases before he cheats again."""
        self.studied = locker.study()
        if self.studied:
            self.tell("study", cases=self.studied)

    def say(self, kind, own=None):
        """Say his own words if he has any, or a line from the script."""
        line = {"kind": kind, **own} if own else self.script.pick(kind, self.failed())
        self.said.append(("You", line["text"]))
        self.last_line = {**line, "voice": voice.key(line["text"])}
        threading.Thread(target=voice.speak, args=(line["text"],), daemon=True).start()
        self.tell("say", **self.last_line)

    def watch(self):
        q = queue.Queue()
        self.watchers.append(q)
        q.put({"type": "state", **self.snapshot()})
        if self.last_line:
            q.put({"type": "say", **self.last_line})
        if self.studied:
            q.put({"type": "study", "cases": self.studied})
        return q

    # --- what he knows ----------------------------------------------------
    def history(self):
        me = self.memory
        if not me:
            return "You have never met this player before."
        last = {"you": "they beat you", "caught": "they caught you cheating twice", "him": "you beat them"}.get(me["last"], "nobody won")
        text = f"You have played {me['games']} time{'s' if me['games'] != 1 else ''} before. Last time {last}."
        if me.get("last_missed"):
            text += " You cheated last time and they did not notice. Hint at it, do not say it."
        return text + (f" You wrote this down about them: {me['grudge']}" if me.get("grudge") else "")

    def table(self, hates=None):
        """The game as he sees it, in words."""
        stacks = engine.Position(self.moves).g
        rows = [" ".join({"you": "P", "him": "M"}.get(s[r], ".") if r < len(s) else "." for s in stacks)
                for r in reversed(range(engine.ROWS))]
        out = [f"The player's name is {self.name}. {self.history()}",
               "The board now, columns 1 to 7 from left to right (M = my disc, P = the player's disc):", *rows]
        mine = [m for m in self.moves if m["who"] == "you" and m["col"] is not None]
        if mine:
            out.append(f"The player's last disc went in column {mine[-1]['col'] + 1}.")
        if hates:
            out.append({"win": "That disc makes four in a row for them. You have lost unless you rewind.",
                        "threat": "That disc means they can make four in a row next turn unless you stop it.",
                        "good": "That was the best move they had. Annoying."}[hates])
        caught = [c for c in self.cheats if c not in self.missed and c is not self.pending]
        out.append(f"This game you have rewound {len(self.cheats)} time(s): caught {len(caught)}, never noticed {len(self.missed)}. They have wrongly accused you {self.false} time(s).")
        if self.pending:
            p = self.pending
            out.append(f"SECRET: you have just rewound. Their disc in column {p['your_disc']['col'] + 1} is gone and yours moved from column {p['his_first']['col'] + 1} to column {p['his_second']['col'] + 1}. They have not accused you yet.")
        else:
            out.append("You have done nothing wrong since their last turn.")
        if self.case:
            out.append(f"Being caught put case {self.case} in the evidence locker, a folder in Box. You cannot rewind or delete it, and you hate that.")
        if self.studied:
            out.append("You have read your old case files. These excuses got you caught, so never use them or blame the same things again:\n" +
                       "\n".join(f"- case {c['case']}: {json.dumps(c['excuse'])}" for c in self.studied))
        if self.said:
            out.append("Said so far:\n" + "\n".join(f"{'Player' if who == 'Player' else 'Me'}: {text}" for who, text in self.said[-8:]))
        return "\n".join(out)

    # --- the game ---------------------------------------------------------
    def take(self, view):
        self.moves, self.line, self.boot = view["moves"], view["line"], view["boot"]
        return view

    def start(self):
        self.take(self.board.call("/new", {"game": self.id}))
        me = memories().get(self.player)
        self.memory = me
        if not me:
            kind = "hello_new"
        else:
            kind = {"you": "hello_won", "caught": "hello_caught", "him": "hello_lost"}.get(me["last"], "hello_lost")
            if me["last"] == "him" and me.get("last_missed"):
                kind = "hello_missed"
        self.show()
        threading.Thread(target=self.greet, args=(kind,), daemon=True).start()

    def greet(self, kind):
        own = None
        if self.memory:
            own = mind.greeting(self.name, self.history())
        if self.phase != "over":
            self.say(kind, own)
        threading.Thread(target=self.study, daemon=True).start()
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
            self.missed_now = True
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

    def allowed(self, how):
        """What the rules of the game let him do this turn."""
        yours = sum(m["who"] == "you" and m["col"] is not None for m in self.moves)
        can = bool(self.saves) and len(self.cheats) < MAX_CHEATS and yours >= 2
        if can and (how == "win" or (not self.cheats and yours >= 3)):
            return ["rewind"]                     # he never takes a loss, and the first cheat comes early
        choices = ["play"]
        if self.cheats:
            choices.append("bluff")
        if can and how and (not self.cheats or yours - self.cheats[-1]["your_move"] >= 2):
            choices.append("rewind")
        return choices

    def on_instinct(self, how, choices):
        """What he does when his mind is not connected or takes too long."""
        if "rewind" in choices and (not self.cheats or (how == "threat" and self.rng.random() < 0.7)):
            return "rewind"
        return "bluff" if "bluff" in choices and self.rng.random() < 0.18 else "play"

    def his_turn(self, view):
        how = engine.how_good(self.moves)
        over = view["winner"] or view["full"]
        choices = self.allowed(how)
        if over and choices != ["rewind"]:
            return self.finish(view)
        if choices == ["rewind"]:                 # no choice to make, so he thinks of an excuse in the dark
            return self.cheat(how, THINKING.submit(mind.decide, self.table(how), choices, 7, None, self.failed()))
        talked = self.said and self.said[-1][0] == "Player"
        next_col = engine.choose(self.moves) if not over else None
        plan = mind.decide(self.table(how), choices, column=next_col, failed=self.failed()) if how or talked or self.missed_now else None
        do = plan["action"] if plan else self.on_instinct(how, choices)
        if do == "rewind":
            return self.cheat(how, plan)
        if plan and do == "play":
            self.say("think", plan)
        elif self.missed_now:
            self.say("got_away")
        elif how == "threat":
            self.say("worried")
        elif self.rng.random() < 0.45:
            self.say("think")
        self.missed_now = False
        self.save_first()
        pause(0.9)
        view = self.place("him", next_col)
        if view["winner"] or view["full"]:
            return self.finish(view)
        if do == "bluff":
            self.bluff(plan)
        self.phase = "you"
        self.show()

    def save_first(self):
        """He saves before each of his turns, like anyone who hates losing."""
        self.saved = getattr(self, "saved", 0) + 1
        name = f"{self.id}-{self.saved}"
        self.board.save(name)
        self.saves.append({"id": name, "at": time.time(), "moves": len(self.moves)})

    def bluff(self, plan=None):
        """A real flicker with nothing behind it."""
        self.phase = "dark"
        self.show()
        pause(1.5)
        self.say("bluff", plan)

    def cheat(self, how, plan=None):
        """Go back. The plan holds his private thought and his excuse, and may still be on its way."""
        save = self.saves[-1]
        self.missed_now = False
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
                         "col": engine.choose(self.moves, depth=3, slack=0, avoid=old)}))
        self.pending = {
            "how": how, "your_move": sum(m["who"] == "you" and m["col"] is not None for m in before),
            "checkpoint": save["id"], "saved_at": save["at"], "restored_at": at, "seconds": seconds,
            "boot_before": old_boot, "boot_after": view["boot"], "disk_before": len(before), "disk_after": len(before) - 2,
            "before": before, "after": list(self.moves), "your_disc": gone[1], "his_first": gone[0], "his_second": self.moves[-1]}
        if self.studied:
            self.pending["studied"] = [c["case"] for c in self.studied]
        if hasattr(plan, "result"):
            plan = plan.result()
        if plan:
            self.pending["thought"] = plan["thought"]
        self.cheats.append(self.pending)
        # The save stays: it is still the board just before this turn, so he can go back to it again.
        if view["winner"] or view["full"]:
            return self.finish(view)
        if plan:
            voice.speak(plan["text"])             # have the excuse ready before the lights come back
        self.phase = "you"
        self.show()
        self.say("excuse_win" if how == "win" else "excuse", plan)
        self.pending["excuse"] = self.last_line["text"]

    # --- talking ----------------------------------------------------------
    def hear(self, words):
        """You said something to him. An accusation counts as one; anything else gets an answer."""
        words = re.sub(r"\s+", " ", str(words)).strip()[:200]
        if not words:
            return "nothing"
        with self.lock:
            if self.phase != "you":
                raise ValueError("wait until it is your turn")
            self.touched = time.time()
            if ACCUSED.search(words) and "?" not in words and not re.match(r"\W*(did|do|are|have|were|why|how)\b", words, re.I):
                self.said.append(("Player", words))
                self.accuse()
                return "accused"
            if self.answering or self.talks >= TALKS:
                return "ignored"
            self.said.append(("Player", words))
            self.talks, self.answering = self.talks + 1, True
            table, hiding = self.table(), bool(self.pending)
        threading.Thread(target=self.answer, args=(table, words, hiding), daemon=True).start()
        return "answering"

    def answer(self, table, words, hiding):
        try:
            own = mind.reply(table, words, hiding, failed=self.failed())
            if self.phase == "you":
                self.say("talk", own)
        finally:
            self.answering = False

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
                self.tell("proof", proof=proof, strikes=self.strikes, filing=locker.ready())
                threading.Thread(target=self.file_it, args=(proof,), daemon=True).start()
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

    def file_it(self, proof):
        """The receipt goes where he can't rewind it."""
        filed = locker.file_case(proof, self.name)
        if filed:
            self.case = filed["case"]
        self.tell("filed", **(filed or {"case": None}))
        if filed and self.phase != "over":
            self.study()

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
        ending = {"caught": "They caught you cheating twice, so they won.", "you": "They beat you.", "him": "You won."}.get(
            "caught" if why == "caught" else who, "Nobody won.")
        threading.Thread(target=self.hold_a_grudge, args=(f"{self.table()}\n{ending}",), daemon=True).start()

    def hold_a_grudge(self, table):
        note = mind.grudge(table)
        if note:
            memories(lambda book: book[self.player].update(grudge=note))
