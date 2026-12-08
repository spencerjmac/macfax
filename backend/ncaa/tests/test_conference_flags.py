"""
Game.is_conference for past seasons from ESPN event data (backfill_conference_flags, Task 2.9).

Invariants pinned here:
- event_flag: conferenceCompetition, False for a conference tournament (type TRNMNT, a postseason event, or a
  note naming a tournament round); None without a boolean flag. "JOURNEY TO THE TOURNEY" is not a tournament.
- bracket_games (seasons before 2010): the run of a conference's last dates that forms a single-elimination
  bracket is its tournament; a round-robin finale is not; no final -> no tournament.
- Two teams of different conferences are never a conference game, whatever ESPN says.
- The command writes only is_conference: neutral_site and every other column stay; --dry-run writes nothing.
- A season without stored ESPN events is left alone unless --fetch, and the command says how many calls it needs.
"""
from datetime import date, timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from ncaa.analytics.conference_flags import bracket_games, event_flag
from ncaa.models import Game, Season, Team, TeamExternalId


def raw(cc=True, typ="STD", note=None, season_type=2, home_id=None, away_id=None):
    comp = {"conferenceCompetition": cc, "type": {"abbreviation": typ},
            "notes": [{"type": "event", "headline": note}] if note else []}
    if home_id:
        comp["competitors"] = [{"homeAway": "home", "team": {"id": home_id}},
                               {"homeAway": "away", "team": {"id": away_id}}]
    return {"season": {"type": season_type}, "competitions": [comp]}


class EventFlagTests(SimpleTestCase):
    def test_flag_and_tournament_marks(self):
        self.assertTrue(event_flag(raw()))
        self.assertFalse(event_flag(raw(cc=False)))
        self.assertFalse(event_flag(raw(typ="TRNMNT")))
        self.assertFalse(event_flag(raw(season_type=3)))
        self.assertFalse(event_flag(raw(note="SEC TOURNAMENT AT NASHVILLE TN")))
        self.assertFalse(event_flag(raw(note="AMERICA EAST PLAYOFFS - QUARTERFINAL")))
        self.assertFalse(event_flag(raw(note="BIG SOUTH CONF CHAMPIONSHIP")))
        self.assertTrue(event_flag(raw(note="JOURNEY TO THE TOURNEY: BIG 12 BASKETBALL")))
        self.assertIsNone(event_flag({"competitions": [{}]}))
        self.assertIsNone(event_flag({"competitions": [None]}))
        self.assertIsNone(event_flag(None))


def round_robin(teams, start):
    """Double round-robin: every pair twice, one round per 3 days. (id, date, winner, loser), the first-listed
    team winning at home."""
    games, n = [], 0
    for leg in range(2):
        for i, a in enumerate(teams):
            for b in teams[i + 1:]:
                n += 1
                games.append((f"r{n}", start + timedelta(days=3 * (n % 6)), *((a, b) if leg == 0 else (b, a))))
    return games


class BracketTests(SimpleTestCase):
    teams = ["a", "b", "c", "d", "e", "f"]

    def test_tournament_with_byes_found_regular_season_not(self):
        reg = round_robin(self.teams, date(2007, 1, 5))
        t0 = max(d for _, d, _, _ in reg) + timedelta(days=3)
        tourney = [("t1", t0, "e", "f"), ("t2", t0, "c", "d"),              # first round; a, b have byes
                   ("t3", t0 + timedelta(1), "a", "e"), ("t4", t0 + timedelta(1), "c", "b"),
                   ("t5", t0 + timedelta(2), "a", "c")]                    # final
        self.assertEqual(bracket_games(reg + tourney), {"t1", "t2", "t3", "t4", "t5"})

    def test_no_tournament_or_no_final(self):
        reg = round_robin(self.teams, date(2007, 1, 5))
        self.assertEqual(bracket_games(reg), set())                         # Ivy-style: no tournament
        t0 = max(d for _, d, _, _ in reg) + timedelta(days=3)
        cut = [("t1", t0, "e", "f"), ("t2", t0, "c", "d"), ("t3", t0 + timedelta(1), "a", "e"),
               ("t4", t0 + timedelta(1), "c", "b")]                         # 2020: final never played
        self.assertEqual(bracket_games(reg + cut), set())


ACC = ["boston-college", "clemson", "duke", "florida-st"]


class CommandTests(TestCase):
    """2006-07 (bracket rule season) and 2012-13 (TRNMNT season), with real 2007 / 2013 conference files."""

    @classmethod
    def setUpTestData(cls):
        for year in (2007, 2013, 2026):
            Season.objects.create(year=year, display_name=f"{year - 1}-{str(year)[2:]}")
        cls.t = {s: Team.objects.create(name=s, slug=s, is_d1=True) for s in ACC + ["baylor"]}
        for n, team in enumerate(cls.t.values(), start=1):
            TeamExternalId.objects.create(team=team, source="espn", external_id=str(n), external_name=team.name,
                                          confidence=1.0)

    def game(self, year, day, home, away, hs, as_, ev, neutral=False, source="espn"):
        ids = {s: str(n) for n, s in enumerate(self.t, start=1)}
        if ev is not None and "competitions" in ev:
            ev["competitions"][0]["competitors"] = [{"homeAway": "home", "team": {"id": ids[home]}},
                                                    {"homeAway": "away", "team": {"id": ids[away]}}]
        return Game.objects.create(season_year=year, game_date=day, home_team=self.t[home], away_team=self.t[away],
                                   status="final", home_score=hs, away_score=as_, neutral_site=neutral,
                                   source=source, source_game_id=f"g{Game.objects.count() + 1}",
                                   raw_json={"_raw": ev} if ev is not None else {"x": 1})

    def run_cmd(self, **kw):
        out = StringIO()
        call_command("backfill_conference_flags", stdout=out, **kw)
        return out.getvalue()

    def test_flags_and_only_is_conference_written(self):
        reg = self.game(2013, date(2013, 1, 5), "duke", "clemson", 70, 60, raw(), neutral=True)
        trn = self.game(2013, date(2013, 3, 15), "duke", "clemson", 70, 60, raw(typ="TRNMNT"), neutral=True)
        cross = self.game(2013, date(2012, 12, 1), "duke", "baylor", 70, 60, raw())    # ESPN says conference
        non = self.game(2013, date(2012, 11, 20), "duke", "florida-st", 70, 60, raw(cc=False))
        before = {g["id"]: g for g in Game.objects.values()}
        self.run_cmd(season=2013, dry_run=True)
        self.assertEqual({g["id"]: g for g in Game.objects.values()}, before)            # dry run: nothing
        self.run_cmd(season=2013)
        got = dict(Game.objects.values_list("id", "is_conference"))
        self.assertEqual([got[g.id] for g in (reg, trn, cross, non)], [True, False, False, False])
        for g in Game.objects.values():
            want = dict(before[g["id"]], is_conference=got[g["id"]])
            self.assertEqual(g, want)                                                  # neutral_site etc. kept

    def test_bracket_rule_before_2010(self):
        d = date(2007, 1, 6)
        pairs = [(a, b) for i, a in enumerate(ACC) for b in ACC[i + 1:]]
        regular = [self.game(2007, d + timedelta(days=4 * i), a, b, 70, 60, raw()) for i, (a, b) in enumerate(pairs)]
        t0 = date(2007, 3, 8)
        semi1 = self.game(2007, t0, "boston-college", "florida-st", 70, 60, raw())       # no TRNMNT, no note
        semi2 = self.game(2007, t0, "clemson", "duke", 70, 60, raw())
        final = self.game(2007, t0 + timedelta(2), "boston-college", "clemson", 70, 60,
                          raw(note="ACC TOURNAMENT AT TAMPA FL"))
        self.run_cmd(season=2007)
        got = dict(Game.objects.values_list("id", "is_conference"))
        self.assertTrue(all(got[g.id] for g in regular))
        self.assertEqual([got[g.id] for g in (semi1, semi2, final)], [False, False, False])

    def test_event_for_other_teams_skipped(self):
        ev = raw(home_id="999", away_id="998")
        g = Game.objects.create(season_year=2013, game_date=date(2013, 1, 5), home_team=self.t["duke"],
                                away_team=self.t["clemson"], status="final", home_score=70, away_score=60,
                                source="espn", source_game_id="x1", raw_json={"_raw": ev})
        self.run_cmd(season=2013)
        g.refresh_from_db()
        self.assertIsNone(g.is_conference)

    def test_season_without_stored_events_needs_fetch(self):
        g = self.game(2026, date(2026, 1, 10), "duke", "clemson", 70, 60, None, source="ncaa")
        client = mock.Mock()
        client.get_scoreboard.return_value = [{"home": {"id": "3"}, "away": {"id": "2"}, "_raw": raw()}]
        with mock.patch("ncaa.utils.ncaa_api.ESPNAPIClient", return_value=client):
            out = self.run_cmd(season=2026)
            self.assertIn("needs 1 ESPN scoreboard calls", out)
            client.get_scoreboard.assert_not_called()
            g.refresh_from_db()
            self.assertIsNone(g.is_conference)
            self.run_cmd(season=2026, fetch=True)
        client.get_scoreboard.assert_called_once_with(date(2026, 1, 10))
        g.refresh_from_db()
        self.assertTrue(g.is_conference)
        self.assertFalse(g.neutral_site)
