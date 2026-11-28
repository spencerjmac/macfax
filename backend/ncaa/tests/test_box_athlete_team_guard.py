"""
The player box sync never attaches a line to an athlete who already has rows this season for a different
team: it skips and logs the line.

2026-11-27: ESPN's box for Valparaiso v Calumet St. Joseph (2025-12-06) listed a Calumet player under the
ESPN athlete id of Xavier's Pape N'Diaye; players are keyed by that id, so the line became a 1-game Calumet
row on him, carrying his Xavier MPR.
"""
from datetime import date

from django.test import TestCase

from ncaa.management.commands.sync_ncaa_player_gamelogs import write_player_rows
from ncaa.models import Game, Player, PlayerGameStats, Team

PGS = dict(starter=True, did_not_play=False, minutes=26, points=2, fg_made=1, fg_attempted=4, fg3_made=0,
           fg3_attempted=0, ft_made=0, ft_attempted=0, rebounds=5, offensive_rebounds=1, defensive_rebounds=4,
           assists=0, turnovers=0, steals=0, blocks=0, fouls=2)


def line(aid, espn_team, name):
    return dict(espn_athlete_id=aid, espn_team_id=espn_team, display_name=name, short_name=name, jersey="1",
                position="F", headshot_url="", game_period=2, **PGS)


class AthleteTeamGuardTests(TestCase):
    def setUp(self):
        self.xavier, self.valpo, self.calumet = (Team.objects.create(slug=s, name=s) for s in ("xavier", "valpo", "calumet"))
        g = lambda h, a, d: Game.objects.create(home_team=h, away_team=a, game_date=d, season_year=2026,  # noqa: E731
                                                status="final", home_score=80, away_score=60, source="ncaa", source_game_id=str(d))
        self.x_game = g(self.xavier, self.valpo, date(2025, 11, 20))
        self.c_game = g(self.valpo, self.calumet, date(2025, 12, 6))
        self.pape = Player.objects.create(espn_athlete_id="5152658", display_name="Pape N'Diaye")
        PlayerGameStats.objects.create(player=self.pape, game=self.x_game, team=self.xavier, **PGS)
        self.team_by_espn = {"2752": self.xavier.pk, "2674": self.valpo.pk, "900": self.calumet.pk}

    def test_line_for_a_different_team_is_skipped_and_reported(self):
        out = []
        write_player_rows(self.c_game.pk, [line("5152658", "900", "Pape N'Diaye"), line("777", "900", "Teammate")],
                          self.team_by_espn, conflicts_out=out)
        self.assertFalse(PlayerGameStats.objects.filter(game=self.c_game, player=self.pape).exists())
        self.assertTrue(PlayerGameStats.objects.filter(game=self.c_game, player__espn_athlete_id="777").exists())
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["espn_athlete_id"], out[0]["team_id"], out[0]["existing_team_ids"]),
                         ("5152658", self.calumet.pk, {self.xavier.pk}))

    def test_unmapped_team_counts_as_different(self):
        out = []
        write_player_rows(self.c_game.pk, [line("5152658", "99999", "Pape N'Diaye")], self.team_by_espn, conflicts_out=out)
        self.assertEqual([c["team_id"] for c in out], [None])
        self.assertFalse(PlayerGameStats.objects.filter(game=self.c_game, player=self.pape).exists())

    def test_same_team_and_re_sync_of_the_same_game_are_kept(self):
        out = []
        write_player_rows(self.x_game.pk, [line("5152658", "2752", "Pape N'Diaye")], self.team_by_espn, conflicts_out=out)
        g2 = Game.objects.create(home_team=self.xavier, away_team=self.calumet, game_date=date(2025, 12, 1),
                                 season_year=2026, status="final", home_score=90, away_score=50, source="ncaa", source_game_id="g2")
        write_player_rows(g2.pk, [line("5152658", "2752", "Pape N'Diaye")], self.team_by_espn, conflicts_out=out)
        self.assertEqual(out, [])
        self.assertEqual(PlayerGameStats.objects.filter(player=self.pape).count(), 2)

    def test_other_seasons_do_not_count(self):
        g = Game.objects.create(home_team=self.valpo, away_team=self.calumet, game_date=date(2026, 12, 6),
                                season_year=2027, status="final", home_score=70, away_score=60, source="ncaa", source_game_id="n")
        out = []
        write_player_rows(g.pk, [line("5152658", "900", "Pape N'Diaye")], self.team_by_espn, conflicts_out=out)
        self.assertEqual(out, [])
        self.assertTrue(PlayerGameStats.objects.filter(game=g, player=self.pape, team=self.calumet).exists())
