"""Watchability score, AP poll cache, and render_games_to_watch's schedule query and self-checks (no browser,
no network)."""

import io
import tempfile
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from PIL import Image

from ncaa.analytics import watchability as w
from ncaa.management.commands import render_games_to_watch as render
from ncaa.models import Game, PowerRanking, PowerRankingRun, Season, Team, TeamExternalId
from ncaa.utils import ap_poll
from ncaa.utils.game_time import ET


def _game(home, away, prob=0.5, hour=19, day=7):
    return {"home": home, "away": away, "home_prob": prob, "tip": datetime(2026, 12, day, hour, tzinfo=ET)}


class WatchabilityTests(SimpleTestCase):
    def test_percentile_is_the_share_of_other_teams_below(self):
        self.assertEqual(w.percentiles({"a": 10.0, "b": 0.0, "c": -10.0}), {"a": 1.0, "b": 0.5, "c": 0.0})

    def test_score_is_weaker_percentile_times_closeness(self):
        quality, closeness, score = w.watchability(0.9, 0.6, 0.75)
        self.assertEqual((quality, closeness), (0.6, 0.5))
        self.assertAlmostEqual(score, 0.3)
        self.assertEqual(w.watchability(0.9, 0.6, 0.25)[1], 0.5)
        with self.assertRaises(ValueError):
            w.watchability(0.9, 0.6, 1.2)

    def test_ranking_drops_unrated_teams(self):
        ratings = {"a": 3.0, "b": 2.0, "c": 1.0}
        ranked = w.rank_games([_game("c", "b"), _game("a", "b"), _game("a", "non-d1")], ratings)
        self.assertEqual([(g["home"], g["away"]) for g in ranked], [("a", "b"), ("c", "b")])


class SelectionTests(SimpleTestCase):
    # AdjEM rank = the number in the team's name; "t1".."t100" unless a test adds its own
    ranks = {f"t{i}": i for i in range(1, 101)}

    def _scored(self, home, away, score=0.1):
        return {**_game(f"t{home}", f"t{away}"), "score": score}

    def _picked(self, games, ap=()):
        scored = sorted(games, key=lambda g: -g["score"])
        found = w.select_games(scored, self.ranks, {f"t{i}": n for n, i in enumerate(ap, 1)})
        return {(int(g["home"][1:]), int(g["away"][1:])): g["why"] for g in found}

    def test_the_two_ways_to_qualify(self):
        games = [self._scored(1, 75), self._scored(2, 76), self._scored(80, 90, 0.72), self._scored(81, 91, 0.719),
                 self._scored(3, 4, 0.9), self._scored(5, 6)]
        self.assertEqual(self._picked(games, ap=[1, 2]), {(1, 75): "a", (80, 90): "b", (3, 4): "b"})

    def test_ranked_v_ranked_always_in_and_outside_the_per_team_maximum(self):
        games = [self._scored(1, 90), self._scored(1, 91), self._scored(1, 92), self._scored(1, 10),
                 self._scored(1, 11), self._scored(1, 12)]
        found = self._picked(games, ap=[1, 90, 91, 92])
        # three ranked games (opponents outside the top 75), plus two of team 1's others: they do not count
        self.assertEqual(sorted(found), [(1, 10), (1, 11), (1, 90), (1, 91), (1, 92)])
        self.assertEqual(found[(1, 90)], "a")
        # ranked v ranked with neither team in the top 75 and a low score still qualifies
        self.assertEqual(self._picked([self._scored(93, 94)] + games[3:], ap=[93, 94])[(93, 94)], "ranked")

    def test_cap_cuts_by_combined_adjem_rank_and_never_ranked_v_ranked(self):
        ranked_games = [self._scored(50 + i, 80 + i) for i in range(3)]
        others = [self._scored(i, 30 + i, 0.72 + (0.001 * i)) for i in range(1, 25)]
        found = self._picked(ranked_games + others, ap=[50, 51, 52, 80, 81, 82])
        self.assertEqual(len(found), w.CAP)
        self.assertTrue({(50, 80), (51, 81), (52, 82)} <= set(found))
        # the three highest combined ranks are cut, although they score best
        self.assertFalse({(22, 52), (23, 53), (24, 54)} & set(found))

    def test_floor_is_filled_by_watchability(self):
        games = [self._scored(1, 2, 0.8), self._scored(3, 4, 0.6), self._scored(5, 6, 0.7), self._scored(7, 8, 0.5)]
        self.assertEqual(self._picked(games), {(1, 2): "b", (5, 6): "floor", (3, 4): "floor"})

    def test_adjem_ranks_and_even_slides(self):
        self.assertEqual(w.adj_ranks({"a": -1.0, "b": 5.0, "c": 2.0}), {"b": 1, "c": 2, "a": 3})
        sizes = {n: [len(s) for s in w.split_slides(list(range(n)))] for n in (3, 8, 9, 15, 22, 24)}
        self.assertEqual(sizes, {3: [3], 8: [8], 9: [5, 4], 15: [8, 7], 22: [8, 7, 7], 24: [8, 8, 8]})


class SlideTests(SimpleTestCase):
    def test_labels(self):
        self.assertEqual(render.date_range_label(date(2026, 12, 6), date(2026, 12, 12)), "December 6–12, 2026")
        self.assertEqual(render.date_range_label(date(2026, 12, 28), date(2027, 1, 3)),
                         "December 28, 2026 – January 3, 2027")
        self.assertEqual(render.tip_label(datetime(2026, 12, 8, 19, 0, tzinfo=ET)), "TUE 7:00 PM ET")
        self.assertEqual(render.tip_label(datetime(2026, 12, 12, 12, 30, tzinfo=ET)), "SAT 12:30 PM ET")

    def test_game_checks(self):
        start, end = date(2026, 12, 6), date(2026, 12, 12)
        good = [_game(f"h{i}", f"a{i}") for i in range(8)]

        def check(games, ap=()):
            return render.check_games(games, start, end, {t: 1 for t in ap})

        self.assertEqual(check(good), [])
        self.assertIn("at least 3", check(good[:2])[0])
        many = [_game(f"h{i}", f"a{i}") for i in range(25)]
        self.assertIn("more than 24", check(many)[0])
        self.assertEqual(check(many, ap=[f"{s}{i}" for s in "ha" for i in range(25)]), [])
        thrice = [_game("x", f"a{i}") for i in range(3)] + good[:5]
        self.assertIn("more than 2", check(thrice)[0])
        self.assertEqual(check(thrice, ap=["x", "a0"]), [])
        late = good[:7] + [_game("h7", "a7", day=13)]
        self.assertIn("outside", check(late)[0])
        overnight = good[:7] + [_game("h7", "a7", hour=1)]
        self.assertIn("overnight", check(overnight)[0])
        self.assertEqual(check(good[:7] + [_game("hawaii", "a7", hour=1)]), [])
        # 12:00-8:59 AM ET is wrong (the NCAA feed's midnight placeholder included); 9 AM is a real tip
        for hour in (0, 8):
            self.assertIn("overnight", check(good[:7] + [_game("h7", "a7", hour=hour)])[0])
        self.assertEqual(check(good[:7] + [_game("h7", "a7", hour=9)]), [])
        self.assertEqual(check(good[:7] + [_game("hawaii", "a7", hour=0)]), [])


def _png(width, height, filled=1.0):
    """Opaque PNG whose left `filled` share of the width is opaque, the rest transparent."""
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    image.paste((200, 0, 0, 255), (0, 0, max(1, round(width * filled)), height))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


class LogoAndRecordTests(SimpleTestCase):
    def test_record_label_puts_the_rank_before_the_record(self):
        self.assertEqual(render.record_label("7-1"), "7-1")
        self.assertEqual(render.record_label("7-1", 12), "#12 7-1")

    def test_logo_size_gives_equal_visible_area(self):
        areas = []
        for width, height in [(100, 100), (200, 80), (80, 120)]:
            w_, h_ = render.logo_size(_png(width, height), ink_area=4000, max_size=(500, 500))
            areas.append(w_ * h_)
        for area in areas:
            self.assertAlmostEqual(area, 4000, delta=120)

    def test_logo_size_counts_only_opaque_pixels(self):
        full = render.logo_size(_png(100, 100), ink_area=4000, max_size=(500, 500))
        half = render.logo_size(_png(100, 100, filled=0.5), ink_area=4000, max_size=(500, 500))
        self.assertGreater(half[0] * half[1], full[0] * full[1] * 1.8)

    def test_logo_size_is_capped_and_keeps_the_aspect_ratio(self):
        width, height = render.logo_size(_png(400, 100), ink_area=1e6, max_size=(190, 108))
        self.assertEqual((width, height), (190, 48))
        width, height = render.logo_size(_png(100, 400), ink_area=1e6, max_size=(190, 108))
        self.assertEqual((width, height), (27, 108))


class Power30RanksTests(TestCase):
    def test_top_30_of_the_latest_run_only(self):
        season = Season.objects.create(year=2027)
        teams = [Team.objects.create(slug=f"t{i}", name=f"t{i}", is_d1=True) for i in range(1, 33)]
        old, new = date(2026, 11, 29), date(2026, 12, 6)
        self.assertRaises(CommandError, render.power30_ranks, 2027)
        for as_of in (old, new):
            PowerRankingRun.objects.create(season=season, as_of_date=as_of, version="v2", n_teams=32)
        for rank, team in enumerate(teams, 1):
            for as_of, shift in ((old, 1), (new, 0)):
                PowerRanking.objects.create(
                    season=season, as_of_date=as_of, version="v2", team=team,
                    rank=rank + shift if as_of == old else rank,
                    score=0, sor_value=0, sor_z=0, sor_rank=1, wab_value=0, wab_z=0, wab_rank=1,
                    gv_value=0, gv_z=0, gv_rank=1, di_wins=0, di_losses=0, q1_wins=0, q1_losses=0)
        ranks = render.power30_ranks(2027)
        self.assertEqual(len(ranks), 30)
        self.assertEqual((ranks["t1"], ranks["t30"]), (1, 30))
        self.assertNotIn("t31", ranks)


class ScheduleTests(TestCase):
    def test_unplayed_d1_games_with_the_ncaa_time_when_it_has_one(self):
        home, away = (Team.objects.create(slug=s, name=s, is_d1=True) for s in ("home", "away"))
        other = Team.objects.create(slug="other", name="other", is_d1=False)

        def add(key, opponent=away, status="scheduled", time="7:00 PM ET", day=date(2026, 12, 8)):
            epoch = int(datetime(day.year, day.month, day.day, 19, tzinfo=ET).timestamp())
            Game.objects.create(season_year=2027, game_date=day, home_team=home, away_team=opponent,
                                status=status, source="ncaa", source_game_id=key, neutral_site=key == "ok",
                                raw_json={"_raw": {"startTime": time, "startTimeEpoch": str(epoch)}})

        add("ok")
        add("tba", time="TBA")
        add("non-d1", opponent=other)
        add("played", status="final")
        add("later", day=date(2026, 12, 20))
        games = render.schedule(2027, date(2026, 12, 6), date(2026, 12, 12))
        self.assertEqual([(g["home"], g["away"], g["neutral"], g["ncaa_tip"] and g["ncaa_tip"].hour) for g in games],
                         [("home", "away", True, 19), ("home", "away", False, None)])


class SingleGameTests(TestCase):
    def test_only_a_scheduled_d1_game_with_a_valid_tip_time(self):
        home, away = (Team.objects.create(slug=s, name=s, is_d1=True) for s in ("h", "a"))
        other = Team.objects.create(slug="o", name="o", is_d1=False)

        def add(key, status="scheduled", opponent=away):
            return Game.objects.create(season_year=2027, game_date=date(2026, 12, 8), home_team=home,
                                       away_team=opponent, status=status, source="ncaa", source_game_id=key,
                                       raw_json={"_raw": {"startTime": "7:00 PM ET", "startTimeEpoch": str(
                                           int(datetime(2026, 12, 8, 19, tzinfo=ET).timestamp()))}})

        with self.assertRaisesMessage(CommandError, "No game with id"):
            render.single_game(999999)
        with self.assertRaisesMessage(CommandError, "not scheduled"):
            render.single_game(add("played", status="final").id)
        with self.assertRaisesMessage(CommandError, "not a D-I v D-I"):
            render.single_game(add("non-d1", opponent=other).id)

        game = add("ok")
        with mock.patch.object(render, "espn_boards", return_value={}):
            found = render.single_game(game.id)
        self.assertEqual((found["home"], found["away"], found["tip_source"]), ("h", "a", "ncaa"))


def _event(home_id, away_id, stamp, valid=True, detail="Tue, December 8th at 7:00 PM EST"):
    return {"date": stamp, "_raw": {"status": {"type": {"detail": detail}}, "competitions": [
        {"timeValid": valid, "competitors": [{"team": {"id": home_id}}, {"team": {"id": away_id}}]}]}}


class TipTimeTests(SimpleTestCase):
    ids = {"home": "1", "away": "2", "other": "3"}

    def _game(self, ncaa_hour=1, day=date(2026, 12, 8), away="away"):
        ncaa = datetime(2026, 12, 8, ncaa_hour, tzinfo=ET) if ncaa_hour is not None else None
        return {"home": "home", "away": away, "date": day, "ncaa_tip": ncaa}

    def test_espn_time_wins_over_the_ncaa_time(self):
        game = self._game()
        render.resolve_tips([game], self.ids, {date(2026, 12, 8): [_event("1", "2", "2026-12-09T00:00Z")]})
        self.assertEqual((game["tip"].hour, game["tip_source"]), (19, "espn"))

    def test_espn_row_a_day_off_still_matches_and_the_same_day_wins(self):
        game = self._game()
        boards = {date(2026, 12, 7): [_event("1", "2", "2026-12-07T23:00Z")]}
        render.resolve_tips([game], self.ids, boards)
        self.assertEqual(game["tip"].day, 7)
        boards[date(2026, 12, 8)] = [_event("1", "2", "2026-12-09T00:00Z")]
        render.resolve_tips([game], self.ids, boards)
        self.assertEqual(game["tip"].day, 8)

    def test_falls_back_to_the_ncaa_time_when_espn_has_no_valid_time(self):
        for boards in ({}, {date(2026, 12, 8): [_event("1", "3", "2026-12-09T00:00Z")]},
                       {date(2026, 12, 8): [_event("1", "2", "2026-12-09T04:00Z", valid=False)]},
                       {date(2026, 12, 8): [_event("1", "2", "2026-12-09T04:00Z", detail="TBD")]}):
            game = self._game(ncaa_hour=20)
            render.resolve_tips([game], self.ids, boards)
            self.assertEqual((game["tip"].hour, game["tip_source"]), (20, "ncaa"))

    def test_no_time_from_either(self):
        game = self._game(ncaa_hour=None)
        render.resolve_tips([game], self.ids, {})
        self.assertEqual((game["tip"], game["tip_source"]), (None, None))


def _poll(day):
    return {"season": 2027, "date": day, "week": "Week 5", "ranks": {"248": 1}}


class ApPollTests(TestCase):
    def test_parse_takes_the_ap_poll_only(self):
        data = {"rankings": [
            {"type": "usa", "ranks": [{"current": 1, "team": {"id": "9"}}]},
            {"type": "ap", "date": "2026-11-30T08:00Z", "season": {"year": 2027},
             "occurrence": {"displayValue": "Week 5"}, "ranks": [{"current": 1, "team": {"id": "248"}}]}]}
        self.assertEqual(ap_poll.parse_poll(data), _poll("2026-11-30"))
        self.assertIsNone(ap_poll.parse_poll({"rankings": data["rankings"][:1]}))

    def test_window_uses_the_newest_poll_on_or_before_its_start_however_old(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            get = lambda day, fetched: ap_poll.poll_for(2027, day, cache, lambda: fetched)
            self.assertIsNone(get(date(2026, 12, 7), None))
            self.assertEqual(get(date(2026, 12, 7), _poll("2026-11-30"))["date"], "2026-11-30")
            self.assertEqual(get(date(2026, 12, 7), _poll("2026-12-07"))["date"], "2026-12-07")
            self.assertEqual(get(date(2026, 12, 6), None)["date"], "2026-11-30")
            self.assertEqual(get(date(2027, 3, 29), None)["date"], "2026-12-07")
            self.assertIsNone(get(date(2026, 11, 23), None))
            self.assertIsNone(ap_poll.poll_for(2028, date(2027, 11, 8), cache, lambda: None))

    def test_core_api_is_used_when_the_site_endpoint_has_no_poll(self):
        core = {"type": "ap", "date": "2026-12-07T08:00Z", "season": {"year": 2027},
                "occurrence": {"displayValue": "Week 6"},
                "ranks": [{"current": 1, "team": {"$ref": "http://x/seasons/2027/teams/248?lang=en"}}]}
        answers = {ap_poll.URL: {"rankings": []}, ap_poll.CORE_URL: core}
        with mock.patch.object(ap_poll, "_get", side_effect=answers.__getitem__), self.assertLogs(ap_poll.logger):
            self.assertEqual(ap_poll.fetch_poll()["ranks"], {"248": 1})

    def test_ranks_map_through_espn_ids(self):
        team = Team.objects.create(slug="houston", name="Houston", is_d1=True)
        TeamExternalId.objects.create(team=team, source="espn", external_id="248")
        self.assertEqual(ap_poll.ranks_by_slug(_poll("2026-11-30")), {"houston": 1})
