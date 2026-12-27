"""Plays whole games against him with pretend Sprites (folders that get copied back)."""
import os, random, sys, tempfile, time, unittest

TMP = tempfile.mkdtemp()
os.environ.update(SL_LOCAL="1", SL_FAST="1", SL_DARK="0", SL_TMP=TMP, SL_DATA=TMP + "/data", SL_BOARD_PORT="8191")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "brain"))
import engine, sprites
from game import Game, memories

BOARD = None
FAILED = []
_recover = Game.recover


def noted_recover(self):
    """A turn that breaks is put right for the player, but it must fail the tests."""
    FAILED.append(self.id)
    _recover(self)


Game.recover = noted_recover


def setUpModule():
    global BOARD
    BOARD = sprites.LocalBoard("t1", 8191)


def tearDownModule():
    BOARD.proc.kill()


def wait(game):
    end = time.time() + 20
    while time.time() < end:
        with game.lock:
            if game.phase in ("you", "over"):
                return
        time.sleep(0.005)
    raise AssertionError("he never finished his turn")


def sit(player="player-one"):
    g = Game(BOARD, player, "Sam")
    g.start()
    return g


def best(g):
    return engine.choose(g.moves, "you", depth=4, slack=0)


def play_until_cheat(g):
    while g.phase == "you" and not g.pending:
        g.your_move(best(g))
        wait(g)
    return g.pending


class NoBrokenTurns(unittest.TestCase):
    def setUp(self):
        FAILED.clear()

    def tearDown(self):
        self.assertEqual(FAILED, [], "a turn broke and had to be recovered")


class Cheating(NoBrokenTurns):
    def test_he_can_rewind_the_turn_he_replayed(self):
        """You win on the very next move after a cheat, so he goes back to the same save again."""
        seen = 0
        for _ in range(40):
            g = sit()
            while g.phase == "you" and not seen:
                cheats = len(g.cheats)
                fresh = g.pending
                g.your_move(best(g)); wait(g)
                if fresh and len(g.cheats) > cheats:
                    self.assertEqual(g.cheats[-1]["checkpoint"], fresh["checkpoint"])
                    self.assertEqual(g.cheats[-1]["disk_before"] - g.cheats[-1]["disk_after"], 2)
                    seen += 1
            if seen:
                return
        self.fail("it never came up in 40 games")

    def test_first_cheat_comes_by_your_third_move_and_is_a_real_restore(self):
        g = sit()
        proof = play_until_cheat(g)
        self.assertTrue(proof)
        self.assertLessEqual(proof["your_move"], 3)
        self.assertNotEqual(proof["boot_before"], proof["boot_after"])
        self.assertEqual(len(g.moves), len(g.truth) - 1)
        self.assertNotEqual(proof["his_first"]["col"], proof["his_second"]["col"])

    def test_catching_him_puts_your_disc_back(self):
        g = sit()
        proof = play_until_cheat(g)
        truth = [(m["who"], m["col"]) for m in g.truth]
        g.accuse(); wait(g)
        self.assertEqual(g.strikes, 1)
        self.assertEqual([(m["who"], m["col"]) for m in g.moves][:len(truth)], truth)
        self.assertIn(("you", proof["your_disc"]["col"]), truth)

    def test_playing_on_lets_him_get_away_with_it(self):
        g = sit()
        play_until_cheat(g)
        g.your_move(best(g)); wait(g)
        self.assertEqual(len(g.missed), 1)
        if g.pending is None and g.phase == "you":
            g.accuse(); wait(g)
            self.assertEqual((g.strikes, g.false), (0, 1))

    def test_false_accusation_costs_a_turn(self):
        g = sit()
        g.your_move(3); wait(g)
        g.accuse(); wait(g)
        self.assertEqual([m["who"] for m in g.moves], ["you", "him", "you", "him"])
        self.assertIsNone(g.moves[2]["col"])

    def test_two_catches_end_it(self):
        for _ in range(12):
            g = sit("catcher-1")
            while g.phase == "you":
                g.accuse() if g.pending else g.your_move(best(g))
                wait(g)
            if g.result["why"] == "caught":
                self.assertEqual(g.result["who"], "you")
                self.assertEqual(memories()["catcher-1"]["last"], "caught")
                return
        self.fail("never caught him twice in 12 games")


class ManyGames(NoBrokenTurns):
    def test_random_games_always_finish_and_the_board_agrees(self):
        ends = {}
        for seed in range(25):
            r = random.Random(seed)
            g = sit("player-rand")
            while g.phase == "you":
                if r.random() < 0.15:
                    g.accuse()
                else:
                    g.your_move(best(g) if r.random() < 0.7 else r.choice(engine.Position(g.moves).legal()))
                wait(g)
                if g.phase == "you" and not g.pending:
                    self.assertEqual(g.moves, g.truth)
            self.assertNotEqual(g.result["why"], "broken")
            self.assertEqual(BOARD.call()["moves"], g.moves)
            ends[g.result["who"], g.result["why"]] = ends.get((g.result["who"], g.result["why"]), 0) + 1
        print("\nhow 25 games ended:", ends)


if __name__ == "__main__":
    unittest.main()
