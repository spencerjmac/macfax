"""
sync_ncaa_pbp drops stints whose player has no box row for the stint's team in that game but has box rows that
season for a different team. Substitutions come from the plays' athlete ids, so a bad ESPN athlete id could open
a stint on the wrong team even after the box sync skipped the line (2025-26: Xavier's Pape N'Diaye had 4 Calumet
stints in Valparaiso v Calumet St. Joseph). A mid-season transfer keeps stints wherever his box row agrees.
"""
from datetime import date

from django.test import TestCase

from ncaa.management.commands.sync_ncaa_pbp import drop_athlete_team_conflicts
from ncaa.models import Game, Player, PlayerGameStats, Team


class PbpAthleteGuardTests(TestCase):
    def setUp(self):
        self.xavier, self.valpo, self.calumet, self.other = (Team.objects.create(slug=s, name=s)
                                                             for s in ("xavier", "valpo", "calumet", "other"))
        g = lambda h, a, d: Game.objects.create(home_team=h, away_team=a, game_date=d, season_year=2026,  # noqa: E731
                                                status="final", home_score=80, away_score=60, source="espn", source_game_id=str(d))
        self.xg, self.cg = g(self.xavier, self.valpo, date(2025, 11, 20)), g(self.valpo, self.calumet, date(2025, 12, 6))
        self.pape = Player.objects.create(espn_athlete_id="5152658", display_name="Pape N'Diaye")
        self.mate = Player.objects.create(espn_athlete_id="777", display_name="Calumet player")
        self.mover = Player.objects.create(espn_athlete_id="888", display_name="Transfer")
        PlayerGameStats.objects.create(player=self.pape, game=self.xg, team=self.xavier, starter=True)
        PlayerGameStats.objects.create(player=self.mate, game=self.cg, team=self.calumet, starter=True)
        PlayerGameStats.objects.create(player=self.mover, game=self.xg, team=self.other, starter=False)   # earlier team
        PlayerGameStats.objects.create(player=self.mover, game=self.cg, team=self.calumet, starter=False)  # new team

    def st(self, player, team, idx=0):
        return {"player": player, "team": team, "stint_index": idx}

    def test_wrong_team_stints_dropped_others_kept(self):
        stints = [self.st(self.pape, self.calumet, 0), self.st(self.pape, self.calumet, 1),
                  self.st(self.mate, self.calumet), self.st(self.mover, self.calumet)]
        kept, report = drop_athlete_team_conflicts(self.cg, stints)
        self.assertEqual([(s["player"], s["team"]) for s in kept], [(self.mate, self.calumet), (self.mover, self.calumet)])
        self.assertEqual(len(report), 1)
        r = report[0]
        self.assertEqual((r["player_id"], r["team_id"], r["season_team_ids"], r["n_stints"]),
                         (self.pape.pk, self.calumet.pk, {self.xavier.pk}, 2))

    def test_unmapped_team_counts_as_different(self):
        kept, report = drop_athlete_team_conflicts(self.cg, [self.st(self.pape, None)])
        self.assertEqual(kept, [])
        self.assertEqual(report[0]["team_id"], None)

    def test_team_less_box_row_of_the_unmapped_side_agrees(self):
        nd = Player.objects.create(espn_athlete_id="555", display_name="Unmapped side")
        PlayerGameStats.objects.create(player=nd, game=self.cg, team=None, starter=True)
        PlayerGameStats.objects.create(player=nd, game=self.xg, team=None, starter=True)
        kept, report = drop_athlete_team_conflicts(self.cg, [self.st(nd, self.calumet)])
        self.assertEqual((len(kept), report), (1, []))

    def test_player_with_no_box_rows_is_kept(self):
        ghost = Player.objects.create(espn_athlete_id="999", display_name="No box rows")
        kept, report = drop_athlete_team_conflicts(self.cg, [self.st(ghost, self.calumet)])
        self.assertEqual((len(kept), report), (1, []))
