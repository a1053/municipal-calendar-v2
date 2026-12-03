import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import league_results as lr  # noqa: E402


def ev(i, date, h, a, hs, as_, done=True):
    return {"id": i, "date": date + "T02:00Z", "competitions": [{"status": {"type": {"completed": done, "state": "post" if done else "pre"}},
            "competitors": [{"homeAway": "home", "score": str(hs), "team": {"id": h}}, {"homeAway": "away", "score": str(as_), "team": {"id": a}}]}]}


class LeagueResultsTest(unittest.TestCase):
    def test_parse_only_finished(self):
        r = lr.results_from_scoreboard({"events": [ev("1", "2026-08-01", "A", "B", 2, 1), ev("2", "2026-08-08", "A", "C", 0, 0, False)]})
        self.assertEqual(r, [{"id": "1", "date": "2026-08-01", "home": "A", "away": "B", "hg": 2, "ag": 1}])

    def test_regular_only_drops_playoffs(self):
        ms = [{"id": str(i), "date": f"2026-08-{i + 1:02d}", "home": "A", "away": "B", "hg": 1, "ag": 0} for i in range(3)]
        self.assertEqual(len(lr.regular_only(ms, rounds=2)), 2)

    def test_archive_complete(self):
        ms = lr.load_archive()
        if ms:  # el archivo real: 12 equipos x 22 partidos / 2
            self.assertEqual(len(ms), 132)


if __name__ == "__main__":
    unittest.main()
