"""
V0-9: /api/cfb/cfp/<season>/. Invariants: every pairing that can happen is precomputed (66 in a 12-team
bracket), campus games get HFA and bowls don't, completed games are locked and advance their real winner, and
nothing anywhere in the payload is a probability.
"""

import re
from datetime import date, datetime, timedelta, timezone

from django.core.cache import cache
from django.test import TestCase

from cfb.bracket import build_bracket, reachable, seeds_of
from cfb.cfp import load_bracket
from cfb.models import CFBGame, CFBTeam, CFBTeamRating

SEASON, AS_OF, HFA = 2026, date(2026, 12, 15), 3.0
PARAMS = {"cap": 100.0, "lam": 3.0, "kappa": 0.7, "lam_fcs": 2.0}
BANNED = re.compile(r"prob|odds|chance|likel|percent|pct|win_?prob|%", re.I)


def walk(value, path=""):
    """Every key and string value in the payload, with where it was found."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield f"{path}.{k}", str(k)
            yield from walk(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from walk(v, f"{path}[{i}]")
    elif isinstance(value, str):
        yield path, value


class BracketApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.cfg = load_bracket(SEASON)
        self.seeds = seeds_of(self.cfg)
        self.teams = {}
        for seed, tid in self.seeds.items():
            self.teams[tid] = CFBTeam.objects.create(espn_id=tid, school=f"Seed {seed}", slug=f"seed-{seed}")
            # Better seed, better rating, one point apart
            CFBTeamRating.objects.create(model="l1-v0", season=SEASON, as_of=AS_OF, team=self.teams[tid],
                                         rating=13.0 - seed, rank=seed, games=1, level="fbs", hfa=HFA,
                                         params=PARAMS)
        kickoff = datetime(2026, 9, 5, 18, tzinfo=timezone.utc)
        for i, seed in enumerate(range(1, 13, 2)):
            self.game(9000 + i, self.seeds[seed], self.seeds[seed + 1], 24, 17, kickoff + timedelta(hours=i))

    def game(self, espn_id, home, away, home_points, away_points, start, completed=True):
        return CFBGame.objects.create(
            espn_id=espn_id, season=SEASON, week=1, season_type="regular", start_date=start,
            home_team=self.teams[home], away_team=self.teams[away], home_level="fbs", away_level="fbs",
            is_neutral=False, completed=completed, home_points=home_points, away_points=away_points)

    def get(self):
        cache.clear()
        response = self.client.get("/api/cfb/cfp/2026/")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def slot(self, data, name):
        return next(s for s in data["slots"] if s["slot"] == name)

    def test_every_possible_pairing_is_precomputed(self):
        data = self.get()
        counts = {s["slot"]: len(s["pairings"]) for s in data["slots"]}
        self.assertEqual(sum(counts.values()), 66)
        self.assertEqual((counts["R1-1"], counts["QF-PEACH"], counts["SF-1"], counts["FINAL"]), (1, 2, 9, 36))
        for name, (home, away) in reachable(self.cfg).items():
            got = {(p["home_id"], p["away_id"]) for p in self.slot(data, name)["pairings"]}
            self.assertEqual(got, {(h, a) for h in home for a in away})
        self.assertEqual(len(data["teams"]), 12)

    def test_no_probability_fields_anywhere(self):
        found = [(path, text) for path, text in walk(self.get()) if BANNED.search(text)]
        self.assertEqual(found, [])
        allowed = {"home_id", "away_id", "home_score", "away_score", "pick_id", "lean"}
        for s in self.get()["slots"]:
            for p in s["pairings"]:
                self.assertEqual(set(p), allowed)

    def test_hfa_on_campus_only_and_scores_agree_with_pick(self):
        data = self.get()
        # 8 hosts 9: rating edge 1 plus HFA 3. The same edge at a bowl would be 1, a lean.
        first = self.slot(data, "R1-1")["pairings"][0]
        self.assertFalse(first["lean"])
        self.assertEqual(first["pick_id"], self.seeds[8])
        qf = {p["away_id"]: p for p in self.slot(data, "QF-ROSE")["pairings"]}
        self.assertTrue(qf[self.seeds[5]]["lean"])          # 4 v 5 neutral: 1 point
        for s in data["slots"]:
            for p in s["pairings"]:
                home_wins = p["home_score"] > p["away_score"]
                self.assertEqual(p["pick_id"], p["home_id"] if home_wins else p["away_id"])
        self.assertEqual(data["champion_id"], self.seeds[1])

    def test_completed_game_is_locked_and_advances_its_winner(self):
        self.assertIsNone(self.slot(self.get(), "R1-1")["result"])
        # 9 beats 8 on campus (our pick was 8)
        self.game(401874295, self.seeds[8], self.seeds[9], 20, 31, datetime(2026, 12, 18, 1, tzinfo=timezone.utc))
        data = self.get()
        result = self.slot(data, "R1-1")["result"]
        self.assertEqual(result["winner_id"], self.seeds[9])
        self.assertEqual(result["scores"], {str(self.seeds[8]): 20, str(self.seeds[9]): 31})
        self.assertEqual(data["picks"]["R1-1"], self.seeds[9])
        self.assertIsNone(self.slot(data, "QF-PEACH")["result"])

    def test_semifinal_result_is_found_by_its_teams(self):
        s, when = self.seeds, datetime(2027, 1, 10, tzinfo=timezone.utc)
        # 9 and 12 win their first-round games, 1 and 4 their quarterfinals
        self.game(401874295, s[8], s[9], 14, 21, when)
        self.game(401874297, s[5], s[12], 14, 21, when)
        self.game(401874342, s[1], s[9], 28, 3, when)
        self.game(401874321, s[4], s[12], 28, 3, when)
        self.game(401874300, s[2], s[3], 10, 7, when)     # the other semifinal event: not SF-1's teams
        self.game(401874301, s[4], s[1], 30, 20, when)    # stored with the sides the other way round
        data = self.get()
        sf = self.slot(data, "SF-1")["result"]
        self.assertEqual(sf["winner_id"], s[4])
        self.assertEqual(sf["scores"], {str(s[4]): 30, str(s[1]): 20})
        self.assertIsNone(self.slot(data, "SF-2")["result"])
        self.assertEqual(data["picks"]["SF-1"], s[4])

    def test_a_game_with_other_teams_than_the_slot_is_left_out(self):
        s = self.seeds
        self.game(401874295, s[8], s[10], 14, 21, datetime(2026, 12, 18, tzinfo=timezone.utc))
        with self.assertLogs("cfb.bracket", "ERROR"):
            data = self.get()
        self.assertIsNone(self.slot(data, "R1-1")["result"])

    def test_404_without_bracket_or_ratings(self):
        self.assertEqual(self.client.get("/api/cfb/cfp/2025/").status_code, 404)
        CFBTeamRating.objects.all().delete()
        cache.clear()
        self.assertEqual(self.client.get("/api/cfb/cfp/2026/").status_code, 404)
        self.assertIsNone(build_bracket(SEASON))
