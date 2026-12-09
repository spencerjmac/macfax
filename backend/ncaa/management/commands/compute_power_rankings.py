"""
Management command: compute_power_rankings
Power 30 rankings as of a date, stored in PowerRanking / PowerRankingRun.

Uses the compute_power30 core (power30_inputs + build_power30) with the constants in
ncaa/analytics/power30_config.py. --version v2 (the default) scores 0.5 z(v1 résumé score) + 0.5 z(power pillar);
--version v1 is the résumé pillar alone. Replaces that date's rows of that version (v1 and v2 runs of a date
coexist); prev_rank comes from the previous stored date of the same version; QA alerts (never blocking, same
thresholds for both versions) compare with that date. --dry-run computes and prints, writes nothing.

Weekly production run: --as-of <Sunday> --late-games-until 06:00, shown as "through <Sunday>". Late games are
those dated the next day that tipped before that time US Eastern (west coast / Hawaii Sunday nights); games
without a stored tip time are left out. The cutoff is stored on PowerRankingRun.

Usage:
    python manage.py compute_power_rankings --season 2027 --as-of 2026-11-29 --late-games-until 06:00 [--dry-run]
        [--version v1|v2]
"""

import csv
import hashlib
from collections import defaultdict
from datetime import date, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max

from ncaa.analytics import power30_config as cfg
from ncaa.analytics.power30 import blend_v2, build_power30
from ncaa.analytics.power30_qa import qa_check
from ncaa.management.commands.backtest_power30 import (COMMITTEE_DIR, commit_sha, global_fingerprint,
                                                       season_fingerprint)
from ncaa.management.commands.compute_power30 import power30_inputs
from ncaa.utils.game_time import late_game_ids, through_q
from ncaa.models import Game, PowerRanking, PowerRankingRun, Season, Team, TeamSeasonMembership

INELIGIBLE_FILE = COMMITTEE_DIR / "ineligible.csv"


def config_snapshot(season_year: int, version: str = None) -> dict:
    version = version or cfg.DEFAULT_VERSION
    if version not in cfg.VERSIONS:
        raise ValueError(f"unknown Power 30 version {version!r}; known: {', '.join(cfg.VERSIONS)}")
    power_weight = (1.0 - cfg.V2_RESUME_WEIGHT) if version == "v2" else cfg.POWER_WEIGHT
    return {"version": version, "evidence": list(cfg.COMMITS) + (list(cfg.V2_COMMITS) if version == "v2" else []),
            "sor_weight": cfg.SOR_WEIGHT, "wab_weight": cfg.WAB_WEIGHT, "gv_weight": cfg.GV_WEIGHT,
            "power_weight": power_weight, "tau": cfg.TAU, "pool_size": cfg.POOL_SIZE,
            "margin_cap": cfg.MARGIN_CAP, "sor_rank": cfg.SOR_RANK, "gv_rank": cfg.GV_RANK,
            "bubble_rank": cfg.bubble_rank(season_year)}


def ineligible_teams(season) -> dict:
    """{team_id: reason}: the committee fixture for its seasons, plus membership reclassifying flags."""
    out = {}
    if INELIGIBLE_FILE.exists():
        with open(INELIGIBLE_FILE, newline="") as fh:
            for r in csv.DictReader(fh):
                if int(r["season"]) == season.year:
                    out[int(r["team_id"])] = r["reason"]
    for tid in TeamSeasonMembership.objects.filter(season=season, is_d1=True, is_reclassifying=True) \
            .values_list("team_id", flat=True):
        out.setdefault(tid, "reclassifying")
    return out


def _rank(values: dict, reverse: bool) -> dict:
    order = sorted(values, key=lambda t: ((-values[t]) if reverse else values[t], t))
    return {t: i for i, t in enumerate(order, start=1)}


def _game_entry(g, team_id, names):
    home = g.home_team_id == team_id
    opp = g.away_team_id if home else g.home_team_id
    us, them = (g.home_score, g.away_score) if home else (g.away_score, g.home_score)
    return {"date": g.game_date.isoformat(), "opponent_id": opp, "opponent": names.get(opp, ""),
            "site": "N" if g.neutral_site else ("H" if home else "A"), "result": "W" if us > them else "L",
            "score": f"{us}-{them}"}


def compute(season, as_of: date, late_until: time = None, version: str = None) -> dict:
    """Everything compute_power_rankings stores for a date, without writing."""
    version = version or cfg.DEFAULT_VERSION
    conf = config_snapshot(season.year, version)
    late_ids = late_game_ids(season.year, as_of, late_until)
    inp = power30_inputs(season.year, as_of, sor_rank=cfg.SOR_RANK, bubble_rank=conf["bubble_rank"],
                         gv_rank=cfg.GV_RANK, margin_cap=cfg.MARGIN_CAP, late_games_until=late_until)
    teams = inp["teams"]
    # v1 is the résumé pillar alone; v2 builds the same résumé-only rows (w_resume 1.0, tau 0) and blends them
    rows, stats = build_power30(teams, inp["wins"], pool_size=cfg.POOL_SIZE, w_resume=cfg.RESUME_WEIGHT,
                                w_sor=cfg.SOR_WEIGHT, w_wab=cfg.WAB_WEIGHT, w_gv=cfg.GV_WEIGHT, tau=cfg.TAU)
    if version == "v2":
        rows = blend_v2(rows, cfg.V2_RESUME_WEIGHT)
    ids = [r["team_id"] for r in rows]
    sor_rank = _rank({t: teams[t]["sor_p"] for t in ids}, reverse=False)
    wab_rank = _rank({t: teams[t]["wab"] for t in ids}, reverse=True)
    gv_rank = _rank({t: teams[t]["game_value"] for t in ids}, reverse=True)
    power_rank = _rank({t: teams[t]["adj_em_prior"] for t in ids}, reverse=True)

    prev_date = (PowerRanking.objects.filter(season=season, version=version, as_of_date__lt=as_of)
                 .aggregate(d=Max("as_of_date"))["d"])
    prev = dict(PowerRanking.objects.filter(season=season, version=version, as_of_date=prev_date)
                .values_list("team_id", "rank")) if prev_date else {}

    prev_run = (PowerRankingRun.objects.filter(season=season, version=version, as_of_date=prev_date).first()
                if prev_date else None)
    prev_late = frozenset()
    if prev_run and prev_run.late_games_until:
        prev_late = late_game_ids(season.year, prev_date, time.fromisoformat(prev_run.late_games_until))

    names = dict(Team.objects.values_list("id", "name"))
    games = list(Game.objects.filter(through_q(as_of, late_ids), season_year=season.year, status="final",
                                     home_score__isnull=False, away_score__isnull=False)
                 .exclude(home_score=0, away_score=0).order_by("game_date", "id"))
    since = defaultdict(list)
    pair = defaultdict(list)
    overall = defaultdict(lambda: [0, 0])          # all final games, incl. non-D-I opponents (public record)
    for g in games:
        win, lose = ((g.home_team_id, g.away_team_id) if g.home_score > g.away_score
                     else (g.away_team_id, g.home_team_id))
        overall[win][0] += 1
        overall[lose][1] += 1
        pair[frozenset((g.home_team_id, g.away_team_id))].append(g)
        if prev_date and g.game_date > prev_date and g.id not in prev_late:   # not in the previous run
            since[g.home_team_id].append(g)
            since[g.away_team_id].append(g)

    inel = ineligible_teams(season)
    rank_of = {t: i for i, t in enumerate(ids, start=1)}
    out = []
    for r in rows:
        t, rk = r["team_id"], r["rank"]
        d = teams[t]
        series = {}
        if rk <= cfg.NEIGHBOR_TOP:
            for nr in (rk - 1, rk + 1):
                if 1 <= nr <= min(cfg.NEIGHBOR_TOP, len(ids)):
                    n = ids[nr - 1]
                    gs = [_game_entry(g, t, names) for g in pair.get(frozenset((t, n)), [])]
                    series[str(n)] = {"neighbor": names.get(n, ""), "neighbor_rank": nr,
                                      "wins": sum(x["result"] == "W" for x in gs),
                                      "losses": sum(x["result"] == "L" for x in gs), "games": gs}
        out.append({"team_id": t, "rank": rk, "score": r["composite"],
                    "sor_value": d["sor_p"], "sor_z": r["z_sor"], "sor_rank": sor_rank[t],
                    "wab_value": d["wab"], "wab_z": r["z_wab"], "wab_rank": wab_rank[t],
                    "gv_value": d["game_value"], "gv_z": r["z_gv"], "gv_rank": gv_rank[t],
                    "power_rank": power_rank[t], "adj_em": d["adj_em_prior"],
                    "overall_wins": overall[t][0], "overall_losses": overall[t][1],
                    "di_wins": d["wins"], "di_losses": d["losses"], "q1_wins": d["q1_w"], "q1_losses": d["q1_l"],
                    "eligible": t not in inel, "ineligible_reason": inel.get(t, ""), "in_pool": r["in_pool"],
                    **({"resume_z": r["z_resume"], "power_z": r["z_power"], "resume_rank": r["resume_rank"],
                        "power_pillar_rank": r["power_pillar_rank"]} if version == "v2" else {}),
                    "prev_rank": prev.get(t),
                    "games_since_prev": [_game_entry(g, t, names) for g in since.get(t, [])] if prev_date else [],
                    "series_vs_neighbors": series})
    assert [x["rank"] for x in out] == list(range(1, len(out) + 1)), "ranks 1..N"
    assert len({x["team_id"] for x in out}) == len(out), "one row per team"
    metrics, flags = qa_check(prev, ids, as_of)
    fp = hashlib.sha256((season_fingerprint(season) + global_fingerprint()).encode()).hexdigest()[:16]
    return {"rows": out, "stats": stats, "version": version, "prev_date": prev_date, "qa_metrics": metrics, "qa_flags": flags,
            "config": conf, "data_fingerprint": fp, "names": names, "rank_of": rank_of,
            "late_games": len(late_ids)}


class Command(BaseCommand):
    help = "Power 30 rankings as of a date (stores PowerRanking rows; --dry-run writes nothing)"

    def create_parser(self, prog_name, subcommand, **kwargs):
        # Django's own --version prints its version; here the flag names the model version.
        kwargs.setdefault("conflict_handler", "resolve")
        return super().create_parser(prog_name, subcommand, **kwargs)

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True)
        parser.add_argument("--as-of", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD")
        parser.add_argument("--late-games-until", type=time.fromisoformat, default=None, metavar="HH:MM",
                            help="Also count games dated the next day that tipped before HH:MM US Eastern")
        parser.add_argument("--version", choices=cfg.VERSIONS, default=cfg.DEFAULT_VERSION,
                            help=f"Model version (default {cfg.DEFAULT_VERSION}; v1 = résumé pillar alone)")
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--show", type=int, default=30, help="Rows to print (default 30)")

    def handle(self, *args, **opt):
        season = Season.objects.filter(year=opt["season"]).first()
        if not season:
            raise CommandError(f"Season {opt['season']} not found")
        as_of = opt["as_of"]
        version = opt["version"]
        res = compute(season, as_of, opt["late_games_until"], version)
        names = res["names"]
        flags = [self._name_flag(f, names) for f in res["qa_flags"]]
        m = res["qa_metrics"]
        if "informational_flags" in m:
            m["informational_flags"] = [self._name_flag(f, names) for f in m["informational_flags"]]
        if not opt["dry_run"]:
            with transaction.atomic():
                PowerRanking.objects.filter(season=season, as_of_date=as_of, version=version).delete()
                PowerRanking.objects.bulk_create([PowerRanking(season=season, as_of_date=as_of, version=version, **r)
                                                  for r in res["rows"]])
                PowerRankingRun.objects.update_or_create(
                    season=season, as_of_date=as_of, version=version,
                    defaults={"commit": commit_sha(), "data_fingerprint": res["data_fingerprint"],
                              "config": res["config"], "n_teams": len(res["rows"]), "prev_date": res["prev_date"],
                              "late_games_until": opt["late_games_until"].strftime("%H:%M")
                              if opt["late_games_until"] else "",
                              "qa_metrics": res["qa_metrics"], "qa_flags": flags})
        self._report(season, as_of, res, flags, opt)

    @staticmethod
    def _name_flag(flag, names):
        if flag.startswith("top-10 move: team "):
            tid, _, rest = flag[len("top-10 move: team "):].partition(" ")
            return f"top-10 move: {names.get(int(tid), tid)} {rest}"
        return flag

    def _report(self, season, as_of, res, flags, opt):
        names = res["names"]
        w = self.stdout.write
        mode = "DRY RUN (nothing written)" if opt["dry_run"] else "stored"
        w(f"Power 30 {res['version']} — {season.year} through {as_of} — {len(res['rows'])} teams — {mode}")
        if opt["late_games_until"]:
            w(f"late games: {res['late_games']} dated {as_of + timedelta(days=1)} that tipped before "
              f"{opt['late_games_until']:%H:%M} ET")
        w(f"config: {res['config']}")
        w(f"data fingerprint {res['data_fingerprint']}; previous stored date: {res['prev_date'] or 'none'}")
        v2 = res["version"] == "v2"
        w(f"{'rk':>3} {'prev':>4}  {'team':24} {'score':>6}  " + (f"{'res':>4} {'pwr':>4}  " if v2 else "")
          + f"{'SOR':>4} {'WAB':>4} {'GV':>4}  {'overall':>7} {'D-I':>6} {'Q1':>5}  {'pow':>4}  note")
        for r in res["rows"][:opt["show"]]:
            note = "" if r["eligible"] else f"ineligible: {r['ineligible_reason']}"
            w(f"{r['rank']:>3} {r['prev_rank'] or '—':>4}  {names.get(r['team_id'], '')[:24]:24} {r['score']:6.3f}  "
              + (f"{r['resume_rank']:>4} {r['power_pillar_rank']:>4}  " if v2 else "")
              + f"{r['sor_rank']:>4} {r['wab_rank']:>4} {r['gv_rank']:>4}  "
              f"{r['overall_wins']:>4}-{r['overall_losses']:<2} {r['di_wins']:>3}-{r['di_losses']:<2} "
              f"{r['q1_wins']:>2}-{r['q1_losses']:<2}  {r['power_rank']:>4}  {note}")
        m = res["qa_metrics"]
        if m.get("compared"):
            w(f"QA vs {res['prev_date']}: median |Δrank| top 30 {m['median_delta_top30']} (limit {m['median_delta_limit']}), "
              f"top-30 turnover {m['turnover_top30']} (limit {m['turnover_limit']}), "
              f"top-10 moves ≥{m['top10_move_limit']}: {len(m['top10_moves'])}")
        else:
            w("QA: first stored date of the season, nothing to compare")
        if m.get("informational"):
            would = "; ".join(m["informational_flags"]) or "nothing"
            w(f"QA alerts: none (informational before Dec 1; would flag: {would})")
        else:
            w("QA alerts: " + ("; ".join(flags) if flags else "none"))
