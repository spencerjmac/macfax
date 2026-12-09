"""
cfb_cfp_project: the MacFax CFP bracket and first-round matchup JSON from stored L1 ratings (plan "Fast track").

    python manage.py cfb_cfp_project --season 2026 [--model l1-v0] [--as-of 2026-12-08] [--out DIR]

Reads the bracket config (cfb/data/cfp/<season>.json), checks it against the stored postseason games, and
writes bracket.json, matchups_first_round.json and report.md. Margins and scores only: no win probabilities
and no simulated odds (L1 v0 failed the probability bar). Campus games use the HFA stored with the ratings
(that season's fit); bowl games are neutral. Read-only on the DB.
"""

import json
from collections import defaultdict
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Max

from cfb.cfp import LABEL, fit_points, load_bracket, run_bracket, validate_bracket
from cfb.l1 import ET
from cfb.models import CFBGame, CFBTeam, CFBTeamRating, CFBTeamSeason


class Command(BaseCommand):
    help = "Project the CFP bracket (margins and scores only) and write matchup JSON."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True)
        parser.add_argument("--model", default="l1-v0")
        parser.add_argument("--as-of", default=None, help="Ratings date (default: latest for model/season)")
        parser.add_argument("--out", default=str(Path.home() / "macfax-runs" / "cfb-v0" / "v0-3"))

    def handle(self, *args, **o):
        season, model = o["season"], o["model"]
        cfg = load_bracket(season)
        errors = validate_bracket(cfg)

        rows = CFBTeamRating.objects.filter(model=model, season=season)
        as_of = o["as_of"] or rows.aggregate(m=Max("as_of"))["m"]
        rows = list(rows.filter(as_of=as_of).select_related("team"))
        if not rows:
            raise CommandError(f"no {model} ratings for {season} as of {as_of}")
        rating = {r.team.espn_id: r.rating for r in rows}
        rank = {r.team.espn_id: r.rank for r in rows}
        hfa, params = rows[0].hfa, rows[0].params

        games = []
        for g in CFBGame.objects.filter(season=season, completed=True, home_points__isnull=False,
                                        away_points__isnull=False).select_related("home_team", "away_team"):
            if str(g.start_date.astimezone(ET).date()) <= str(as_of):
                games.append(g)
        fcs = {g.home_team.espn_id for g in games if g.home_level == "fcs"} | \
              {g.away_team.espn_id for g in games if g.away_level == "fcs"}
        points = fit_points([{"home_id": g.home_team.espn_id, "away_id": g.away_team.espn_id,
                              "is_neutral": g.is_neutral, "home_points": g.home_points,
                              "away_points": g.away_points} for g in games],
                            fcs, lam=params["lam"], lam_fcs=params["lam_fcs"])

        # Bracket vs stored games (CFBD ids = ESPN ids): teams, host and neutral flag where the game exists.
        seeds = {int(k): v for k, v in cfg["seeds"].items()}
        stored = {g.espn_id: g for g in CFBGame.objects.filter(
            espn_id__in=[x["espn_id"] for x in cfg["games"] if x["espn_id"]]).select_related("home_team", "away_team")}
        checks, results = [], {}
        for x in cfg["games"]:
            g = stored.get(x["espn_id"]) if x["espn_id"] else None
            if g is None:
                checks.append(f"{x['slot']}: not in stored games yet (teams TBD)")
                continue
            want = {s: seeds[int(x[s].split(":")[1])] for s in ("home", "away") if x[s].startswith("seed:")}
            got = {"home": g.home_team.espn_id, "away": g.away_team.espn_id}
            bad = [s for s in want if want[s] != got[s]] + (["neutral"] if g.is_neutral != x["neutral"] else [])
            if bad:
                errors.append(f"{x['slot']}: stored game {g.espn_id} disagrees on {bad}")
            checks.append(f"{x['slot']}: stored game {g.espn_id} {'OK' if not bad else 'MISMATCH'}")
            if g.completed and g.home_points is not None:
                results[g.espn_id] = got["home"] if g.home_points > g.away_points else got["away"]
        if errors:
            raise CommandError("bracket config failed: " + "; ".join(errors))
        if missing := [t for t in seeds.values() if t not in rating]:
            raise CommandError(f"seeded teams without ratings: {missing}")

        record = defaultdict(lambda: [0, 0])
        for g in games:
            hw = g.home_points > g.away_points
            record[g.home_team.espn_id][0 if hw else 1] += 1
            record[g.away_team.espn_id][1 if hw else 0] += 1
        fbs = [t for t in rating if t not in fcs and t in points.off]
        mean_off = sum(points.off[t] for t in fbs) / len(fbs)
        mean_def = sum(points.dfn[t] for t in fbs) / len(fbs)
        conf = dict(CFBTeamSeason.objects.filter(season=season).values_list("team__espn_id", "conference"))
        seed_of = {v: k for k, v in seeds.items()}
        team_rows = {t.espn_id: t for t in CFBTeam.objects.filter(espn_id__in=seeds.values())}

        def team(tid):
            t = team_rows[tid]
            w, l = record[tid]
            return {"espn_id": tid, "slug": t.slug, "school": t.school, "mascot": t.mascot,
                    "abbreviation": t.abbreviation, "color": t.color, "alt_color": t.alt_color,
                    "logo_url": t.logo_url, "conference": conf.get(tid, ""), "seed": seed_of[tid],
                    "record": f"{w}-{l}", "rating": round(rating[tid], 1), "fbs_rank": rank[tid],
                    "adj_points_for": round(points.mu + points.off[tid] - mean_def, 1),
                    "adj_points_against": round(points.mu + mean_off - points.dfn[tid], 1)}

        bracket = run_bracket(cfg, rating, hfa, points, results)
        meta = {"label": LABEL, "model": model, "season": season, "ratings_as_of": str(as_of),
                "constants": params, "campus_hfa": round(hfa, 2), "probabilities": None,
                "note": "Margins and scores only. Win probabilities failed the v0 bar and are not published.",
                "score_model": {"mu": round(points.mu, 2), "eta": round(points.eta, 2),
                                "games": len(games), "lam": params["lam"], "lam_fcs": params["lam_fcs"]}}
        teams = {tid: team(tid) for tid in seeds.values()}

        def game_json(b):
            fav = b["home"] if b["margin_home"] >= 0 else b["away"]
            return {**{k: b[k] for k in ("slot", "round", "espn_id", "bowl", "site", "date", "neutral")},
                    "hfa_applied": 0.0 if b["neutral"] else round(hfa, 2),
                    "home": teams[b["home"]], "away": teams[b["away"]],
                    "projected_margin_home": b["margin_home"],
                    "favorite": teams[fav]["school"], "favorite_by": abs(b["margin_home"]),
                    "projected_score": {"home": b["score_home_int"], "away": b["score_away_int"],
                                        "home_exact": b["score_home"], "away_exact": b["score_away"],
                                        "total": b["total"]},
                    "pick": teams[b["advances"]]["school"], "played_winner": b["played_winner"]}

        out = Path(o["out"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        all_games = [game_json(b) for b in bracket]
        first = [g for g in all_games if g["round"] == "first_round"]
        (out / "bracket.json").write_text(json.dumps(
            {**meta, "bracket": cfg["label"], "format": cfg["format"], "checks": checks,
             "teams": sorted(teams.values(), key=lambda t: t["seed"]), "games": all_games,
             "champion_pick": all_games[-1]["pick"]}, indent=2))
        (out / "matchups_first_round.json").write_text(json.dumps({**meta, "games": first}, indent=2))

        lines = [f"# {cfg['label']}: MacFax bracket (v0)", "", f"_{LABEL}_", "",
                 f"Model {model}, ratings as of {as_of}, constants {params}. Campus HFA {hfa:.2f}; bowls neutral. "
                 "Margins and scores only: no win probabilities.", "",
                 "| Slot | Game | Site | Projected | Score | Pick |", "|---|---|---|---|---|---|"]
        for g in all_games:
            h, a = g["home"], g["away"]
            lines.append(f"| {g['slot']} | ({h['seed']}) {h['school']} v ({a['seed']}) {a['school']} | "
                         f"{g['site'] or g['bowl']} | {g['favorite']} by {g['favorite_by']:.1f} | "
                         f"{h['school']} {g['projected_score']['home']}, {a['school']} {g['projected_score']['away']} | "
                         f"{g['pick']} |")
        lines += ["", f"Champion pick: **{all_games[-1]['pick']}**", "", "Checks:"] + [f"- {c}" for c in checks]
        (out / "report.md").write_text("\n".join(lines) + "\n")
        self.stdout.write("\n".join(lines))
