import os, sys, unittest
os.environ["SL_LOCAL"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "brain"))
import voice


class Limits(unittest.TestCase):
    def test_voice_stops_at_the_daily_limit(self):
        voice._spent.clear()
        self.assertTrue(voice.afford("spoken", 39_999))
        self.assertFalse(voice.afford("spoken", 2))
        self.assertTrue(voice.afford("heard", 1))


if __name__ == "__main__":
    unittest.main()
