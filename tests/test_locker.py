"""Every catch is filed, nothing private is in the file, and the game carries on if Box does not."""
import os, sys, tempfile, time, unittest

TMP = tempfile.mkdtemp()
os.environ.update(SL_LOCAL="1", SL_FAST="1", SL_DARK="0", SL_TMP=TMP, SL_DATA=TMP + "/data", SL_BOARD_PORT="8197")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "brain"), HERE]
import fake_box
os.environ["SL_BOX_URL"] = fake_box.serve()
import engine, lines, locker, mind, sprites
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
        fake_box.FILES.clear(); fake_box.FOLDERS.clear(); locker._folder.clear(); locker._read.clear(); fake_box.READS.clear(); locker._today.clear()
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

    def file_old_case(self, n, excuse):
        m = {"who": "you", "col": 1, "at": 0}
        fake_box.FILES[f"case-{n:04d}.pdf"] = locker.draw(n, {
            "saved_at": 0, "restored_at": 0, "seconds": 1, "checkpoint": "x", "disk_before": 2, "disk_after": 0, "boot_before": "a", "boot_after": "b",
            "before": [m], "after": [m], "your_disc": m, "his_first": m, "his_second": m, "excuse": excuse}, "Zebedee")

    def test_he_reads_his_latest_cases_and_only_once(self):
        for n, e in enumerate(["It was the soup.", "Zebedee sneezed (loudly). Naïve…", "A moth!", "The cat did it."], 1):
            self.file_old_case(n, e)
        read = locker.study()
        self.assertEqual([(c["case"], c["excuse"]) for c in read], [(4, "The cat did it."), (3, "A moth!"), (2, "My opponent sneezed (loudly). Naïve…")])
        locker.study()
        self.assertEqual(len(fake_box.READS), 3)

    def test_the_excuse_that_failed_is_filed_and_then_studied(self):
        g, _ = self.catch()
        wait(lambda: g.studied)
        self.assertEqual(g.studied[0]["case"], 1)
        self.assertIn("These excuses got you caught", g.table())
        self.assertEqual(locker.excuse_in(fake_box.FILES["case-0001.pdf"]), locker.nameless(g.cheats[0]["excuse"], "Zebedee"))

    def test_a_case_without_an_excuse_is_passed_over(self):
        self.file_old_case(1, "A ghost.")
        self.file_old_case(2, None)
        self.assertEqual([c["case"] for c in locker.study()], [1])

    def test_he_never_repeats_an_excuse_that_failed(self):
        failed = ["Sorry, I sneezed. Everything is exactly how we left it.", "Old wiring. So, where were we?"]
        for _ in range(60):
            self.assertFalse(lines.used_up(lines.Script("Sam").pick("excuse", failed)["text"], failed))
            self.assertNotEqual(mind.something_to_blame(failed), "a sneeze")
        self.assertTrue(lines.used_up("That was only me sneezing. Your turn.", failed))
        self.assertFalse(lines.used_up("The neighbours again. Your turn.", failed))

    def test_a_daily_limit(self):
        locker._today.update(day=time.strftime("%Y-%m-%d"), cases=locker.DAILY)
        _, told = self.catch()
        self.assertIsNone(told["filed"]["case"])


if __name__ == "__main__":
    unittest.main()
