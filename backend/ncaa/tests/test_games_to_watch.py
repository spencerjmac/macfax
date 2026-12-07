"""Watchability score and render_games_to_watch's schedule query and self-checks (no browser, no network)."""

import io
from datetime import date, datetime
from unittest import mock

from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from PIL import Image

from ncaa.analytics import watchability as w
from ncaa.management.commands import render_games_to_watch as render
from ncaa.models import Game, PowerRanking, PowerRankingRun, Season, Team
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

    def test_pick_takes_at_most_two_games_per_team(self):
        ranked = [_game("a", "b"), _game("a", "c"), _game("d", "a"), _game("d", "e"), _game("f", "g")]
        picked = w.pick_games(ranked, count=3)
        self.assertEqual([(g["home"], g["away"]) for g in picked], [("a", "b"), ("a", "c"), ("d", "e")])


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
        self.assertEqual(render.check_games(good, start, end), [])
        self.assertEqual(len(render.check_games(good[:7], start, end)), 1)
        thrice = [_game("x", f"a{i}") for i in range(3)] + good[:5]
        self.assertIn("more than 2", render.check_games(thrice, start, end)[0])
        late = good[:7] + [_game("h7", "a7", day=13)]
        self.assertIn("outside", render.check_games(late, start, end)[0])
        overnight = good[:7] + [_game("h7", "a7", hour=1)]
        self.assertIn("overnight", render.check_games(overnight, start, end)[0])
        self.assertEqual(render.check_games(good[:7] + [_game("hawaii", "a7", hour=1)], start, end), [])
        # 12:00-8:59 AM ET is wrong (the NCAA feed's midnight placeholder included); 9 AM is a real tip
        for hour in (0, 8):
            self.assertIn("overnight", render.check_games(good[:7] + [_game("h7", "a7", hour=hour)], start, end)[0])
        self.assertEqual(render.check_games(good[:7] + [_game("h7", "a7", hour=9)], start, end), [])
        self.assertEqual(render.check_games(good[:7] + [_game("hawaii", "a7", hour=0)], start, end), [])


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
            PowerRankingRun.objects.create(season=season, as_of_date=as_of, version="t", n_teams=32)
        for rank, team in enumerate(teams, 1):
            for as_of, shift in ((old, 1), (new, 0)):
                PowerRanking.objects.create(
                    season=season, as_of_date=as_of, team=team, rank=rank + shift if as_of == old else rank,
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
