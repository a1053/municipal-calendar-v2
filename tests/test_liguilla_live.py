import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import liguilla_live as L  # noqa: E402


def ev(i, slug, date, home, away, hs, as_, state, leg):
    side = lambda ha, t, sc: {"homeAway": ha, "score": str(sc), "team": {"id": t, "displayName": "T" + t, "logo": ""}}  # noqa: E731
    return {"id": i, "date": date, "season": {"slug": slug}, "competitions": [{
        "status": {"displayClock": "90'", "type": {"state": state}}, "leg": {"value": leg},
        "competitors": [side("home", home, hs), side("away", away, as_)]}]}


def rows():
    return [{"team_id": str(i), "name": "T" + str(i), "pos": i, "pj": 22, "pts": 50 - 3 * i, "gf": 30 - i, "gc": 15 + i,
             "g": 10, "e": 5, "p": 7, "dg": 0, "is_municipal": i == 2} for i in range(1, 13)]


SB = {"events": [
    ev("1", "apertura---semifinal-qualifiers", "2026-12-03T02:00Z", "5", "4", 1, 0, "post", 1),
    ev("2", "apertura---semifinal-qualifiers", "2026-12-05T21:00Z", "4", "5", 0, 0, "pre", 2),
    ev("3", "apertura---semifinal-qualifiers", "2026-12-03T21:00Z", "6", "3", 0, 0, "pre", 1),
    ev("4", "apertura---semifinal-qualifiers", "2026-12-06T17:00Z", "3", "6", 0, 0, "pre", 2),
    ev("9", "clausura---finals", "2026-05-01T00:00Z", "1", "2", 1, 0, "post", 1),
]}


class LiguillaLiveTest(unittest.TestCase):
    def test_stage_of(self):
        self.assertEqual(L.stage_of("apertura---semifinal-qualifiers"), "previa")
        self.assertEqual(L.stage_of("apertura---semifinals"), "semis")
        self.assertEqual(L.stage_of("apertura---finals"), "final")
        self.assertIsNone(L.stage_of("clausura---quarterfinals"))
        self.assertIsNone(L.stage_of("torneo-apertura"))

    def test_series_only_current_tournament(self):
        s = L.series_from_scoreboard(SB, "apertura")
        self.assertEqual(len(s), 2)
        self.assertEqual({tuple(x["ids"]) for x in s}, {("4", "5"), ("3", "6")})
        self.assertEqual([l["n"] for l in s[0]["legs"]], [1, 2])

    def test_probabilities_are_consistent(self):
        out = L.build(rows(), SB, [], "apertura", "Apertura 2026", "x", sims=4000)
        t = out["teams"]
        self.assertAlmostEqual(sum(v["p_champion"] for v in t.values()), 100, delta=0.5)
        self.assertAlmostEqual(sum(v["p_final"] for v in t.values()), 200, delta=0.5)
        self.assertAlmostEqual(sum(v["p_semis"] for v in t.values()), 400, delta=0.5)
        self.assertEqual(t["1"]["p_semis"], 100.0)
        self.assertAlmostEqual(t["3"]["p_previa"] + t["6"]["p_previa"], 100, delta=0.2)
        a = next(s for s in out["series"] if s["a"] == "4")
        self.assertEqual(a["agg"], [0, 1])      # 5.º ganó la ida 1-0
        self.assertEqual(a["played"], 1)

    def test_played_leg_moves_odds(self):
        base = L.build(rows(), {"events": [e for e in SB["events"] if e["id"] in ("2", "3", "4", "1")]}, [], "apertura", "x", "x", sims=6000)
        lost = {"events": [dict(e) for e in SB["events"]]}
        lost["events"][0] = ev("1", "apertura---semifinal-qualifiers", "2026-12-03T02:00Z", "5", "4", 3, 0, "post", 1)
        out = L.build(rows(), lost, [], "apertura", "x", "x", sims=6000)
        self.assertGreater(out["teams"]["5"]["p_previa"], base["teams"]["5"]["p_previa"])

    def test_tiebreak_goes_to_better_seed(self):
        m = L.Model(rows(), 1)
        legs = [{"n": 1, "home": "6", "away": "3", "hg": 1, "ag": 1, "state": "post", "minute": None},
                {"n": 2, "home": "3", "away": "6", "hg": 0, "ag": 0, "state": "post", "minute": None}]
        self.assertEqual(m.play("3", "6", legs)[0], "3")

    def test_leg_probs(self):
        out = L.build(rows(), SB, [], "apertura", "x", "x", sims=500)
        s = next(x for x in out["series"] if x["a"] == "4")
        self.assertIsNone(s["legs"][0]["p"])          # la ida ya se jugó
        p = s["legs"][1]["p"]
        self.assertAlmostEqual(sum(p), 100, delta=0.2)
        self.assertGreater(p[0], p[2])                # el mejor ubicado cierra de local
        m = L.Model(rows(), 1)
        live = {"home": "1", "away": "12", "hg": 2, "ag": 0, "state": "in", "minute": 85}
        self.assertGreater(L.leg_probs(m, live)[0], 95)

    def test_liguilla_form_counts(self):
        series = L.series_from_scoreboard(SB, "apertura")
        adj = {r["team_id"]: r for r in L.with_liguilla_form(rows(), series)}
        base = {r["team_id"]: r for r in rows()}
        self.assertEqual(adj["5"]["gf"], base["5"]["gf"] + 2)     # Guastatoya ganó la ida 1-0
        self.assertEqual(adj["4"]["gc"], base["4"]["gc"] + 2)
        self.assertEqual(adj["3"]["pj"], base["3"]["pj"])         # Mixco aún no jugó

    def test_ratings_use_venue_and_recency(self):
        ms = []
        for i in range(60):   # A anota mucho de local; B poco; el resto es parejo
            ms.append({"date": f"2026-08-{i % 28 + 1:02d}", "id": str(i), "home": "A" if i % 2 else "C", "away": "B" if i % 2 else "A",
                       "hg": 3 if i % 2 else 1, "ag": 1, "w": 1})
        r = L.ratings(ms)
        self.assertGreater(r["att_h"]["A"], r["att_a"]["A"])
        self.assertIsNone(L.ratings(ms[:5]))

    def test_vuelta_depends_on_ida(self):
        m = L.Model(rows(), 1)
        first = lambda hg, ag: {"n": 1, "home": "6", "away": "3", "hg": hg, "ag": ag, "state": "post", "minute": None}  # noqa: E731
        vuelta = {"n": 2, "home": "3", "away": "6", "state": "pre", "hg": 0, "ag": 0, "minute": None}
        behind = L.leg_probs(m, vuelta, first(2, 0))   # el local (3) perdió la ida 0-2
        ahead = L.leg_probs(m, vuelta, first(0, 2))    # el local ganó la ida 2-0
        free = L.leg_probs(m, vuelta, {**first(0, 0), "state": "pre"})
        self.assertGreater(behind[0], ahead[0])         # el que va abajo ataca más
        self.assertGreater(behind[0], free[0] - 0.01 * 0)  # y mejora respecto del promedio
        self.assertAlmostEqual(sum(free), 100, delta=0.3)

    def test_none_without_series(self):
        self.assertIsNone(L.build(rows(), {"events": []}, [], "apertura", "x", "x"))


if __name__ == "__main__":
    unittest.main()
