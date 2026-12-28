"""His mind can only do what the game allows, and the game carries on without it."""
import os, sys, tempfile, time, unittest

TMP = tempfile.mkdtemp()
os.environ.update(SL_LOCAL="1", SL_FAST="1", SL_DARK="0", SL_TMP=TMP, SL_DATA=TMP + "/data", SL_BOARD_PORT="8195")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "brain"), HERE]
import fake_gemini
os.environ["SL_GEMINI_URL"] = fake_gemini.serve()
import engine, mind, sprites
from game import Game, memories

BOARD = None


def setUpModule():
    global BOARD
    BOARD = sprites.LocalBoard("m1", 8195)


def tearDownModule():
    BOARD.proc.kill()


def wait(check, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.01)
    raise AssertionError("it never happened")


class Mind(unittest.TestCase):
    def setUp(self):
        fake_gemini.ANSWER[0] = fake_gemini.usual
        fake_gemini.SEEN.clear()
        mind._resting.clear(); mind._used.clear()

    def sit(self, player="mind-player"):
        g = Game(BOARD, player, "Sam")
        g.start()
        wait(lambda: g.last_line)
        return g

    def play(self, g, col=None):
        g.your_move(engine.choose(g.moves, "you", depth=4, slack=0) if col is None else col)
        wait(lambda: g.phase in ("you", "over"))

    def test_an_excuse_that_failed_is_turned_down(self):
        said = iter(["Blame the cat for that.", "The cat again.", "The cat, honestly."])
        fake_gemini.ANSWER[0] = lambda m, p, f: {"action": "rewind", "thought": "No.", "mood": "innocent", "say": next(said, "A bus went past. Your turn.")}
        plan = mind.decide("table", ["rewind"], 6, None, ["It was the cat."])
        self.assertEqual(plan["text"], "A bus went past. Your turn.")

    def cheated(self, g):
        while not g.pending:
            self.assertEqual(g.phase, "you")
            self.play(g)
        return g.pending

    def test_his_own_excuse_and_his_thought_reach_the_receipt(self):
        g = self.sit("receipt-1")
        proof = self.cheated(g)
        wait(lambda: g.last_line["kind"] == "excuse")
        self.assertEqual(g.last_line["text"], "I was here the whole time and nothing happened.")
        self.assertEqual(proof["thought"], "Three in a row. Absolutely not.")

    def test_he_cannot_do_what_the_game_does_not_allow(self):
        fake_gemini.ANSWER[0] = lambda m, p, f: {"thought": "x", "action": "flip the table", "say": "Ha.", "mood": "smug"}
        self.assertIsNone(mind.decide("board", ["play", "bluff"]))
        fake_gemini.ANSWER[0] = lambda m, p, f: {"thought": "x", "action": "rewind", "say": "Ha.", "mood": "smug"}
        self.assertIsNone(mind.decide("board", ["play"]))

    def test_a_busy_model_hands_over_to_the_next(self):
        fake_gemini.ANSWER[0] = lambda m, p, f: 429 if m == mind.MODELS[0] else fake_gemini.usual(m, p, f)
        self.assertEqual(mind.decide("board", ["play"])["action"], "play")
        self.assertEqual([m for m, _ in fake_gemini.SEEN], mind.MODELS[:2])
        self.assertGreater(mind._resting[mind.MODELS[0]], time.time() + 30)
        mind.decide("board", ["play"])
        self.assertEqual(fake_gemini.SEEN[-1][0], mind.MODELS[1])

    def test_a_stalled_answer_is_asked_for_again(self):
        def stall(m, p, f):
            if len(fake_gemini.SEEN) < 3:
                time.sleep(5)
            return fake_gemini.usual(m, p, f)
        fake_gemini.ANSWER[0] = stall
        self.assertEqual(mind.decide("board", ["play"])["action"], "play")
        self.assertEqual([m for m, _ in fake_gemini.SEEN], [*mind.MODELS, mind.MODELS[0]])

    def test_a_slow_model_is_overtaken(self):
        fake_gemini.ANSWER[0] = lambda m, p, f: (time.sleep(4) if m == mind.MODELS[0] else None) or fake_gemini.usual(m, p, f)
        started = time.time()
        self.assertEqual(mind.decide("board", ["play"])["action"], "play")
        self.assertLess(time.time() - started, 2.2)

    def test_a_broken_or_slow_mind_never_stops_the_game(self):
        for answer in (lambda *a: 500, lambda *a: "not json", lambda *a: {"say": ""}, lambda *a: ["what"], lambda *a: time.sleep(5) or 500):
            mind._resting.clear()
            fake_gemini.ANSWER[0] = answer
            started = time.time()
            self.assertIsNone(mind.decide("board", ["play"], timeout=1))
            self.assertLess(time.time() - started, 1.5)
        fake_gemini.ANSWER[0] = lambda *a: 500
        self.assertTrue(self.cheated(self.sit("broken-1")))

    def test_only_an_accusation_counts_as_one(self):
        g = self.sit("talker-1")
        for words in ("Did you cheat?", "Where did my disc go", "I would never cheat", "You look worried", "are you cheating"):
            self.assertEqual(g.hear(words), "answering", words)
            wait(lambda: not g.answering)
            self.assertEqual(g.last_line["kind"], "talk")
        self.assertEqual(g.false, 0)
        for i, words in enumerate(("You cheated!", "Cheater!", "You're cheating.", "you just cheated")):
            wait(lambda: g.phase == "you")
            self.assertEqual(g.hear(words), "accused", words)
            self.assertEqual(g.false, i + 1)

    def test_he_knows_what_you_said_and_what_he_did(self):
        g = self.sit("talker-2")
        g.hear("You look worried"); wait(lambda: not g.answering)
        self.cheated(g)
        self.assertIn("Player: You look worried", fake_gemini.SEEN[-1][1])
        g.hear("Where did my disc go"); wait(lambda: not g.answering)
        self.assertIn("SECRET: you have just rewound", fake_gemini.SEEN[-1][1])

    def test_he_keeps_a_grudge_and_brings_it_up(self):
        g = self.sit("grudge-1")
        while g.phase == "you":
            g.accuse() if g.pending else self.play(g)
            wait(lambda: g.phase in ("you", "over"))
        wait(lambda: memories()["grudge-1"].get("grudge"))
        fake_gemini.SEEN.clear()
        self.sit("grudge-1")
        self.assertIn("Sam said I looked worried", fake_gemini.SEEN[0][1])

    def test_he_stops_at_the_daily_limit(self):
        for m in mind.MODELS:
            mind.pick_model()
            mind._used[m] = mind.DAILY
        self.assertIsNone(mind.decide("board", ["play"]))
        self.assertEqual(fake_gemini.SEEN, [])

    def test_a_confession_is_never_said(self):
        lines = iter(["Let us restart the turn.", "My processors blinked.", "A moth. Enormous. Your go."])
        fake_gemini.ANSWER[0] = lambda m, p, f: {"thought": "x", "action": "rewind", "say": next(lines), "mood": "innocent"}
        self.assertEqual(mind.decide("board", ["rewind"])["text"], "A moth. Enormous. Your go.")

    def test_no_talk_of_lights_on_a_fair_turn(self):
        lines = iter(["The lights flickered but you saw that wrong.", "I have seen better moves in a nursery."])
        fake_gemini.ANSWER[0] = lambda m, p, f: {"thought": "x", "action": "play", "say": next(lines), "mood": "smug"}
        self.assertEqual(mind.decide("board", ["play"])["text"], "I have seen better moves in a nursery.")

    def test_no_alibi_when_he_is_innocent(self):
        lines = iter(["The cat bumped the board.", "How dare you. I am hurt."])
        fake_gemini.ANSWER[0] = lambda m, p, f: {"say": next(lines), "mood": "angry"}
        self.assertEqual(mind.reply("board", "Did you cheat?")["text"], "How dare you. I am hurt.")
        fake_gemini.ANSWER[0] = lambda m, p, f: {"say": "The cat bumped the board.", "mood": "innocent"}
        self.assertEqual(mind.reply("board", "Did you cheat?", True)["text"], "The cat bumped the board.")

    def test_what_he_says_is_cleaned_up(self):
        self.assertEqual(mind.clean('**No.** "Never"\n<b>'), "No. Never b")
        self.assertLessEqual(len(mind.clean("word " * 200)), 191)


if __name__ == "__main__":
    unittest.main()
