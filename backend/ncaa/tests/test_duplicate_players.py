"""
Duplicate NCAA players and one athlete-id space for lineups (2026-11-29).

ESPN gave some players a second athlete id; our box rows carried one and the play-by-play the other (2025-26 High
Point's Terry Anderson: box 5241590, plays 5108084). The box row's starter never subbed out, a sixth player came
on, and RAPM's 5v5 segments dropped most of those games.

Invariants:
- normalize_name ignores accents, punctuation and Jr./II-V suffixes;
- merge_ncaa_players folds the duplicate into the keeper: rows move, clashing season rows go, the duplicate's ESPN id
  becomes a PlayerEspnAlias of the keeper, the duplicate is deleted; it refuses different names and two box rows in
  one game, and rehearses unless --apply; the plays (GamePlay) move with the rest;
- espn_player_map / canonical_espn_ids resolve aliases; the box sync writes an alias id's line to the keeper;
- sync_ncaa_pbp takes starters from the summary (same id space as the plays) when it lists five a side, else the box;
- lineup_integrity counts team-games with a stint player without a box row and with 5v5 possessions < 0.5x box.
"""
from datetime import date
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from ncaa.analytics.player_value.lineup_integrity import integrity_note, lineup_integrity
from ncaa.management.commands.sync_ncaa_pbp import choose_starters, renumber_stint_indexes
from ncaa.management.commands.sync_ncaa_player_gamelogs import write_player_rows
from ncaa.models import (Game, GamePlay, Player, PlayerEspnAlias, PlayerGameStats, PlayerGameStint, PlayerSeasonStats, Season,
                         Team, TeamGameStats, TeamSeasonMembership)
from ncaa.utils.ncaa_api import ESPNAPIClient
from ncaa.utils.player_ids import canonical_espn_ids, espn_player_map, normalize_name

Y = 2026


def box(player, team, game, starter=True, minutes=40):
    return PlayerGameStats(player=player, team=team, game=game, starter=starter, minutes=minutes, points=10,
                           fg_made=4, fg_attempted=10, fg3_made=1, fg3_attempted=3, ft_made=1, ft_attempted=2,
                           rebounds=5, offensive_rebounds=1, defensive_rebounds=4, assists=2, turnovers=2, steals=1,
                           blocks=0, fouls=2)


def stint(player, team, game, idx=0, period=1, start=1200, end=0):
    return PlayerGameStint(player=player, team=team, game=game, stint_index=idx, period=period, clock_start_secs=start,
                           clock_end_secs=end, secs_on=start - end, pts_scored=35, pts_allowed=33, plus_minus=2,
                           team_fgm=14, team_fga=30, team_fg3m=4, team_fta=10, team_tov=6, team_oreb=4, team_dreb=12,
                           opp_fgm=13, opp_fga=30, opp_fg3m=3, opp_fta=8, opp_tov=6, opp_oreb=4, opp_dreb=12)


class NamesTests(TestCase):
    def test_normalize_name(self):
        self.assertEqual(normalize_name("Ilija Milijaševic"), normalize_name("Ilija Milijasevic"))
        self.assertEqual(normalize_name("Vanti Erving Jr."), normalize_name("Vanti Erving"))
        self.assertEqual(normalize_name("Calvin Sirmans III"), "calvin sirmans")
        self.assertEqual(normalize_name("Dre'Sean Roberts"), "dresean roberts")
        self.assertNotEqual(normalize_name("Naby Ngom"), normalize_name("Naby Diaw"))


class MergeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=Y, display_name="2025-26")
        cls.a, cls.b = (Team.objects.create(slug=s, name=s, is_d1=True) for s in ("hp", "gw"))
        cls.g1, cls.g2, cls.g3 = (Game.objects.create(home_team=cls.a, away_team=cls.b, game_date=date(2026, 1, d),
                                                      season_year=Y, status="final", source="espn",
                                                      source_game_id=f"e{d}") for d in (1, 2, 3))

    def setUp(self):
        self.keeper = Player.objects.create(espn_athlete_id="5241590", display_name="Terry Anderson")
        self.dup = Player.objects.create(espn_athlete_id="5108084", display_name="Terry Anderson")
        PlayerGameStats.objects.bulk_create([box(self.keeper, self.a, self.g1), box(self.keeper, self.a, self.g2),
                                             box(self.dup, self.a, self.g3)])
        PlayerGameStint.objects.bulk_create([stint(self.keeper, self.a, self.g1), stint(self.dup, self.a, self.g1, idx=0, start=900),
                                             stint(self.dup, self.a, self.g2)])
        PlayerSeasonStats.objects.create(player=self.keeper, season=self.season, team=self.a, gp=2)
        PlayerSeasonStats.objects.create(player=self.dup, season=self.season, team=self.a, gp=1)
        GamePlay.objects.bulk_create([
            GamePlay(game=self.g3, seq=1, period=1, clock_secs=1200, team=self.a, event=GamePlay.Event.STARTER,
                     home_score=0, away_score=0, player=self.dup),
            GamePlay(game=self.g3, seq=2, period=1, clock_secs=1100, team=self.a, event=GamePlay.Event.MADE_2,
                     points=2, home_score=2, away_score=0, player=self.keeper, player2=self.dup),
        ])

    def merge(self, *extra):
        out = StringIO()
        call_command("merge_ncaa_players", "--pair", f"{self.dup.pk}:{self.keeper.pk}", *extra, stdout=out)
        return out.getvalue()

    def test_rehearsal_writes_nothing(self):
        out = self.merge()
        self.assertIn("REHEARSAL", out)
        self.assertTrue(Player.objects.filter(pk=self.dup.pk).exists())
        self.assertFalse(PlayerEspnAlias.objects.exists())

    def test_apply_folds_the_duplicate_into_the_keeper(self):
        out = self.merge("--apply", "--expect", "1")
        self.assertFalse(Player.objects.filter(pk=self.dup.pk).exists())
        self.assertEqual(PlayerEspnAlias.objects.get(espn_athlete_id="5108084").player_id, self.keeper.pk)
        self.assertEqual(set(PlayerGameStats.objects.filter(player=self.keeper).values_list("game_id", flat=True)),
                         {self.g1.pk, self.g2.pk, self.g3.pk})                         # g3's line moved
        self.assertEqual(PlayerSeasonStats.objects.filter(player=self.keeper).count(), 1)   # clashing row deleted
        self.assertEqual(PlayerGameStint.objects.filter(player=self.keeper, game=self.g2).count(), 1)  # moved
        self.assertEqual(PlayerGameStint.objects.filter(player=self.keeper, game=self.g1).count(), 1)  # slot clash: deleted
        self.assertIn(f"GAMES {self.g1.pk} {self.g2.pk} {self.g3.pk}", out)
        # the plays name the keeper (both player links)
        self.assertEqual(list(GamePlay.objects.filter(game=self.g3).order_by("seq").values_list("player", "player2")),
                         [(self.keeper.pk, None), (self.keeper.pk, self.keeper.pk)])
        self.assertEqual(espn_player_map()["5108084"].pk, self.keeper.pk)
        self.assertEqual(canonical_espn_ids(["5108084", "5241590", "x"]), {"5108084": "5241590"})

    def test_refuses_different_names_and_shared_games(self):
        other = Player.objects.create(espn_athlete_id="9", display_name="Someone Else")
        with self.assertRaises(CommandError):
            call_command("merge_ncaa_players", "--pair", f"{other.pk}:{self.keeper.pk}", "--apply", stdout=StringIO())
        PlayerGameStats.objects.create(**{f.name: getattr(box(self.dup, self.a, self.g1), f.name)
                                          for f in PlayerGameStats._meta.fields if f.name != "id"})
        with self.assertRaises(CommandError):
            self.merge("--apply")
        self.assertTrue(Player.objects.filter(pk=self.dup.pk).exists())
        with self.assertRaises(CommandError):
            self.merge("--expect", "2")

    def test_box_sync_writes_an_alias_line_to_the_keeper(self):
        self.merge("--apply")
        g4 = Game.objects.create(home_team=self.a, away_team=self.b, game_date=date(2026, 1, 4), season_year=Y,
                                 status="final", source="espn", source_game_id="e4")
        row = {"espn_athlete_id": "5108084", "display_name": "Terry Anderson", "short_name": "T. Anderson",
               "jersey": "1", "position": "G", "headshot_url": "", "espn_team_id": "2272", "game_period": 2,
               **{k: getattr(box(self.keeper, self.a, g4), k) for k in (
                   "starter", "did_not_play", "minutes", "points", "fg_made", "fg_attempted", "fg3_made",
                   "fg3_attempted", "ft_made", "ft_attempted", "rebounds", "offensive_rebounds",
                   "defensive_rebounds", "assists", "turnovers", "steals", "blocks", "fouls")}}
        n_players = Player.objects.count()
        write_player_rows(g4.pk, [row], {"2272": self.a.pk})
        self.assertEqual(Player.objects.count(), n_players)                            # no new duplicate
        self.assertTrue(PlayerGameStats.objects.filter(player=self.keeper, game=g4).exists())


class StartersTests(TestCase):
    SUMMARY = {"boxscore": {"players": [
        {"team": {"id": "2272"}, "statistics": [{"athletes": [
            {"athlete": {"id": f"h{i}"}, "starter": i < 5} for i in range(8)]}]},
        {"team": {"id": "2241"}, "statistics": [{"athletes": [
            {"athlete": {"id": f"a{i}"}, "starter": i < 5} for i in range(7)]}]},
    ]}}

    def test_summary_starters(self):
        st = ESPNAPIClient.summary_starters(self.SUMMARY)
        self.assertEqual(st, {**{f"h{i}": "2272" for i in range(5)}, **{f"a{i}": "2241" for i in range(5)}})
        self.assertEqual(ESPNAPIClient.summary_starters({}), {})

    def test_choose_summary_when_five_a_side_else_box(self):
        summary = ESPNAPIClient.summary_starters(self.SUMMARY)
        box_st = {"old": "2272"}
        self.assertEqual(choose_starters(summary, box_st, "2272", "2241"), (summary, "summary"))
        four = {k: v for k, v in summary.items() if k != "h0"}
        self.assertEqual(choose_starters(four, box_st, "2272", "2241"), (box_st, "box"))
        self.assertEqual(choose_starters({}, box_st, "2272", "2241"), (box_st, "box"))


class RenumberTests(TestCase):
    def test_two_ids_of_one_player_get_distinct_indexes(self):
        p = Player(pk=1, espn_athlete_id="a", display_name="A")
        q = Player(pk=2, espn_athlete_id="b", display_name="B")
        stints = [{"player": p, "stint_index": 0, "period": 1, "clock_start_secs": 1200},    # id 5241590
                  {"player": p, "stint_index": 0, "period": 1, "clock_start_secs": 600},     # alias 5108084
                  {"player": p, "stint_index": 1, "period": 2, "clock_start_secs": 1200},
                  {"player": q, "stint_index": 0, "period": 1, "clock_start_secs": 1200}]
        out = renumber_stint_indexes(stints)
        self.assertEqual([s["stint_index"] for s in out], [0, 1, 2, 0])
        self.assertEqual(len({(s["player"].pk, s["stint_index"]) for s in out}), 4)


class IntegrityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=Y, display_name="2025-26")
        cls.a, cls.b = (Team.objects.create(slug=s, name=s, is_d1=True) for s in ("hp", "gw"))
        for t in (cls.a, cls.b):
            TeamSeasonMembership.objects.create(season=cls.season, team=t, is_d1=True)
        cls.clean, cls.bad = (Game.objects.create(home_team=cls.a, away_team=cls.b, game_date=date(2026, 1, d),
                                                  season_year=Y, status="final", source="espn", source_game_id=f"i{d}")
                              for d in (1, 2))
        players = {t: [Player.objects.create(espn_athlete_id=f"{t.slug}{i}", display_name=f"{t.slug} {i}")
                       for i in range(5)] for t in (cls.a, cls.b)}
        cls.extra = Player.objects.create(espn_athlete_id="hp-dup", display_name="hp 0")
        rows, stints = [], []
        for g in (cls.clean, cls.bad):
            for t, opp, ha in ((cls.a, cls.b, "H"), (cls.b, cls.a, "A")):
                TeamGameStats.objects.create(game=g, team=t, opponent=opp, home_away=ha, pts=70, fga=60, fta=20,
                                             tov=12, oreb=8)
                for p in players[t]:
                    rows.append(box(p, t, g))
                    for per in (1, 2):
                        stints.append(stint(p, t, g, idx=per - 1, period=per))
        for per in (1, 2):   # a sixth player on court the whole bad game, with no box row
            stints.append(stint(cls.extra, cls.a, cls.bad, idx=per - 1, period=per))
        PlayerGameStats.objects.bulk_create(rows)
        PlayerGameStint.objects.bulk_create(stints)

    def test_counts_unboxed_and_low_team_games(self):
        r = lineup_integrity(Y)
        self.assertEqual(r["team_games"], 4)
        self.assertEqual(r["unboxed"], 1)
        self.assertEqual(r["low"], 2)            # six on court: no valid 5v5 segment for either side of that game
        self.assertEqual(set(r["flagged_keys"]), {(self.bad.pk, self.a.pk), (self.bad.pk, self.b.pk)})
        self.assertIn("stint player without box row 1, 5v5 poss < 0.5x box 2", integrity_note(r))
        out = StringIO()
        call_command("check_ncaa_lineup_integrity", "--season", str(Y), "--list", stdout=out)
        self.assertIn(f"game {self.bad.pk} team {self.a.pk}", out.getvalue())
