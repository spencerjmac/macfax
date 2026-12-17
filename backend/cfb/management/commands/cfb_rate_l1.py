"""
cfb_rate_l1: L1 v0 ratings for one season as of a date, written to cfb_cfbteamrating.

    python manage.py cfb_rate_l1 --season 2026 --as-of 2026-12-08 [--params "cap=100,lam=3,kappa=0.7,lam_fcs=2"]

The prior chain runs 2013 -> season-1 (final ratings each season) with the same constants. Rows are labeled
--model (default "l1-v0"; constants cfb.l1.L1_V0, which --params overrides key by key). The HFA stored on each
row is that season's fit, the one used for campus games. Replaces that model/season/as-of's rows.
"""

from collections import defaultdict
from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from cfb.l1 import ET, L1_V0, build_season, final_ratings, run_chain, solve_season
from cfb.management.commands.cfb_backtest_l1 import load_games
from cfb.models import CFBGame, CFBTeam, CFBTeamRating
from cfb.providers.cfbd import CFBDClient


class Command(BaseCommand):
    help = "Write L1 v0 ratings for a season as of a date."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True)
        parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
        parser.add_argument("--params", default="")
        parser.add_argument("--model", default="l1-v0")
        parser.add_argument("--top", type=int, default=25)

    def handle(self, *args, **o):
        params = dict(L1_V0)
        if o["params"]:
            params.update({k: float(v) for k, v in (kv.split("=") for kv in o["params"].split(","))})
        season, as_of = o["season"], o["as_of"]
        history = load_games(CFBDClient(max_calls=2), with_benchmarks=False)
        chain = run_chain([build_season(y, history[y]) for y in sorted(history) if y < season], params)
        prior = chain[max(chain)]["ratings"] if chain else {}

        games = []
        for g in CFBGame.objects.filter(season=season, completed=True, home_points__isnull=False,
                                        away_points__isnull=False).select_related("home_team", "away_team"):
            if g.start_date.astimezone(ET).date() > as_of:
                continue
            games.append({"espn_id": g.espn_id, "home_id": g.home_team.espn_id, "away_id": g.away_team.espn_id,
                          "home_level": g.home_level, "away_level": g.away_level, "is_neutral": g.is_neutral,
                          "home_points": g.home_points, "away_points": g.away_points, "start_date": g.start_date})
        s = build_season(season, games)
        ratings, hfa, fcs = final_ratings(s, solve_season(s, params, prior))
        played = defaultdict(int)
        for g in games:
            played[g["home_id"]] += 1
            played[g["away_id"]] += 1
        level = dict(zip(s.team_ids, ["fcs" if f else "fbs" for f in s.is_fcs]))
        fbs_order = sorted((t for t in ratings if level[t] == "fbs"), key=lambda t: -ratings[t])
        rank = {t: i + 1 for i, t in enumerate(fbs_order)}
        team_pk = dict(CFBTeam.objects.values_list("espn_id", "id"))
        with transaction.atomic():
            CFBTeamRating.objects.filter(model=o["model"], season=season, as_of=as_of).delete()
            CFBTeamRating.objects.bulk_create([
                CFBTeamRating(model=o["model"], season=season, as_of=as_of, team_id=team_pk[t], rating=r,
                              rank=rank.get(t), games=played[t], level=level[t], hfa=hfa, params=params)
                for t, r in ratings.items()])
        names = dict(CFBTeam.objects.values_list("espn_id", "school"))
        self.stdout.write(f"{season} as of {as_of}: {len(games)} games, {len(ratings)} teams written "
                          f"({o['model']}); HFA {hfa:.2f}; FCS level {fcs:.1f}")
        for t in fbs_order[:o["top"]]:
            self.stdout.write(f"  {rank[t]:3d}. {names[t]:22s} {ratings[t]:+6.1f}  ({played[t]} g)")
