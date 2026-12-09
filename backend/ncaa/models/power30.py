"""
Power 30 rankings — PowerRanking, PowerRankingRun.

One PowerRanking row per team with games, per (season, as_of_date, version). compute_power_rankings replaces a
date's rows for its version as a set and writes one PowerRankingRun with its provenance and QA alerts; v1 and
v2 runs of the same date coexist. Constants: ncaa/analytics/power30_config.py.
"""

from django.db import models

from .base import Season
from .teams import Team


class PowerRanking(models.Model):
    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name="power_rankings")
    as_of_date = models.DateField(help_text="Games on or before this date count")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="power_rankings")
    version = models.CharField(max_length=16, default="v1", help_text="Model version of the run (v1, v2)")

    rank = models.IntegerField(help_text="Power 30 rank among teams with games (1 = best)")
    score = models.FloatField(help_text="v1: résumé score 0.35 z(SOR) + 0.30 z(WAB) + 0.35 z(GV), pool z-scores. "
                                        "v2: 0.5 z(résumé score) + 0.5 z(power pillar)")
    resume_z = models.FloatField(null=True, blank=True, help_text="v2: pool z of the v1 résumé score")
    power_z = models.FloatField(null=True, blank=True, help_text="v2: pool z of the power pillar (AdjEM)")
    resume_rank = models.IntegerField(null=True, blank=True, help_text="v2: rank on the résumé score alone")
    power_pillar_rank = models.IntegerField(null=True, blank=True,
                                            help_text="v2: rank on the power pillar alone (mean AdjEM z, "
                                                      "with and without the BPR prior)")

    sor_value = models.FloatField(help_text="SOR: P(as-of #25 team does at least as well); lower is better")
    sor_z = models.FloatField(help_text="z of -logit(SOR) on the pool (higher is better)")
    sor_rank = models.IntegerField()
    wab_value = models.FloatField(help_text="Wins above bubble")
    wab_z = models.FloatField()
    wab_rank = models.IntegerField()
    gv_value = models.FloatField(help_text="Game value: mean points above the as-of #5 team's expected margin")
    gv_z = models.FloatField()
    gv_rank = models.IntegerField()

    power_rank = models.IntegerField(null=True, blank=True,
                                     help_text="As-of AdjEM rank (with BPR prior); information only")
    adj_em = models.FloatField(null=True, blank=True)

    overall_wins = models.IntegerField(default=0,
                                       help_text="All final games through as_of_date, incl. non-D-I (public record)")
    overall_losses = models.IntegerField(default=0)
    di_wins = models.IntegerField(help_text="D-I v D-I wins through as_of_date (the model's games)")
    di_losses = models.IntegerField()
    q1_wins = models.IntegerField()
    q1_losses = models.IntegerField()

    eligible = models.BooleanField(default=True, help_text="Eligible for the NCAA tournament this season")
    ineligible_reason = models.CharField(max_length=32, blank=True, default="",
                                         help_text="apr / ncaa_infractions / self_imposed / reclassifying")

    in_pool = models.BooleanField(default=False)
    prev_rank = models.IntegerField(null=True, blank=True, help_text="Rank at the previous stored date this season")
    games_since_prev = models.JSONField(
        default=list, blank=True,
        help_text="[{date, opponent_id, opponent, site, result, score}] after the previous stored date")
    series_vs_neighbors = models.JSONField(
        default=dict, blank=True,
        help_text="Top 40 only: season series vs the teams ranked one above and one below")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["season", "as_of_date", "version", "team"],
                                               name="uniq_power_ranking_season_date_version_team")]
        indexes = [models.Index(fields=["season", "as_of_date", "version", "rank"])]
        ordering = ["season", "as_of_date", "version", "rank"]

    def __str__(self):
        return f"{self.season_id} {self.as_of_date} #{self.rank} {self.team_id}"


class PowerRankingRun(models.Model):
    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name="power_ranking_runs")
    as_of_date = models.DateField()
    computed_at = models.DateTimeField(auto_now=True)
    version = models.CharField(max_length=16)
    commit = models.CharField(max_length=64, blank=True, default="")
    data_fingerprint = models.CharField(max_length=64, blank=True, default="")
    config = models.JSONField(default=dict, help_text="Constants used (power30_config)")
    n_teams = models.IntegerField()
    prev_date = models.DateField(null=True, blank=True)
    late_games_until = models.CharField(
        max_length=5, blank=True, default="",
        help_text="HH:MM ET: games dated as_of_date + 1 that tipped before it are included ('' = none)")
    qa_metrics = models.JSONField(default=dict, blank=True,
                                  help_text="median_delta_top30, turnover_top30, top10_moves vs prev_date")
    qa_flags = models.JSONField(default=list, blank=True, help_text="Alerts (never block a run)")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["season", "as_of_date", "version"],
                                               name="uniq_power_ranking_run_season_date_version")]
        ordering = ["season", "as_of_date", "version"]

    def __str__(self):
        return f"Power 30 {self.version} {self.season_id} {self.as_of_date}"
