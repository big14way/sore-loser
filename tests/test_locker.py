"""Every catch is filed, nothing private is in the file, and the game carries on if Box does not."""
import os, sys, tempfile, time, unittest

TMP = tempfile.mkdtemp()
os.environ.update(SL_LOCAL="1", SL_FAST="1", SL_DARK="0", SL_TMP=TMP, SL_DATA=TMP + "/data", SL_BOARD_PORT="8197")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "brain"), HERE]
import fake_box
os.environ["SL_BOX_URL"] = fake_box.serve()
import engine, locker, sprites
from game import Game

BOARD = None


def setUpModule():
    global BOARD
    BOARD = sprites.LocalBoard("l1", 8197)


def tearDownModule():
    BOARD.proc.kill()


def wait(check, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.01)
    raise AssertionError("it never happened")


class Locker(unittest.TestCase):
    def setUp(self):
        fake_box.FILES.clear(); fake_box.FOLDERS.clear(); locker._folder.clear(); locker._today.clear()
        fake_box.BROKEN[0], fake_box.LINK[0] = None, "https://app.box.com/s/abc123"

    def catch(self):
        """Play until he cheats, catch him, and return the game and what the page was told."""
        g = Game(BOARD, "locker-player", "Zebedee")
        g.start()
        q = g.watch()
        while g.phase == "you" and not g.pending:
            g.your_move(engine.choose(g.moves, "you", depth=4, slack=0))
            wait(lambda: g.phase in ("you", "over"))
        self.assertTrue(g.pending)
        g.pending["thought"] = "Zebedee (that rat) had three in a row. Zebedee's face! Naïve…"
        g.accuse()
        events = []
        def told():
            while not q.empty():
                events.append(q.get())
            return any(e["type"] == "filed" for e in events)
        wait(told)
        wait(lambda: g.phase in ("you", "over"))
        return g, {e["type"]: e for e in events}

    def test_a_catch_is_filed_with_a_link(self):
        g, told = self.catch()
        self.assertTrue(told["proof"]["filing"])
        self.assertEqual((told["filed"]["case"], told["filed"]["url"]), (1, "https://app.box.com/s/abc123/file/901"))
        self.assertIn("case 1 in the evidence locker", g.table())
        page = fake_box.FILES["case-0001.pdf"]
        self.assertTrue(page.startswith(b"%PDF-1.4"))
        self.assertIn(told["proof"]["proof"]["checkpoint"].encode(), page)

    def test_the_players_name_is_not_in_the_file(self):
        self.catch()
        self.assertNotIn(b"zebedee", fake_box.FILES["case-0001.pdf"].lower())

    def test_the_boards_in_the_file_differ_by_the_cheat(self):
        _, told = self.catch()
        p = told["proof"]["proof"]
        self.assertEqual(p["before"][:-2], p["after"][:-1])
        self.assertEqual(p["before"][-2:], [p["his_first"], p["your_disc"]])

    def test_a_taken_number_is_skipped(self):
        fake_box.FILES["case-0002.pdf"] = b"x"
        _, told = self.catch()
        self.assertEqual(told["filed"]["case"], 3)

    def test_without_a_shared_folder_there_is_no_link(self):
        fake_box.LINK[0] = None
        _, told = self.catch()
        self.assertEqual((told["filed"]["case"], told["filed"]["url"]), (1, None))

    def test_the_game_goes_on_when_box_is_down(self):
        fake_box.BROKEN[0] = 503
        g, told = self.catch()
        self.assertIsNone(told["filed"]["case"])
        self.assertEqual((g.strikes, g.phase), (1, "you"))

    def test_a_daily_limit(self):
        locker._today.update(day=time.strftime("%Y-%m-%d"), cases=locker.DAILY)
        _, told = self.catch()
        self.assertIsNone(told["filed"]["case"])


if __name__ == "__main__":
    unittest.main()
