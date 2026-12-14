"""
Scorecard S2 (read-only, no network): matchup vs baselines, leave-one-champion-out for the Crystal Ball,
Trapezoid and Landscape title line, and non-D-I game counts vs Torvik. See backtesting/scorecard/s2.py.

    python manage.py scorecard_s2 --run-dir ~/Workspace/macfax-runs/n1-walkforward/run1 \
        --torvik-dir ~/Workspace/macfax-runs/scorecard-s1/torvik_raw --out-dir ~/Workspace/macfax-runs/scorecard-s2/run1
"""

from __future__ import annotations

import json
import math
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from django.core.management.base import BaseCommand
from django.db import connection

from backtesting.management.commands.scorecard_s1 import _j, f3

LIVE_N2 = ("Live forecast log (prod, read 2026-12-13; `evidence/N2/prod_checks_2026-12-12.txt` on branch "
           "audit/n2-live 98b5f65): 243 pregame snapshots for games of Dec 7–13, model version 1.0; 215 scored "
           "(Dec 13: 2 of 30 final when read). Stored summary, 215 games: margin MAE 9.44, total MAE 14.38, "
           "Brier 0.1492. Different season (2026-27), prod's stored ratings, early-season games; context only, "
           "not comparable game for game with the walk-forward.")

FINISHES = "Champ, Runner-Up, Final Four"


class Command(BaseCommand):
    help = "Scorecard S2: matchup, leave-one-champion-out, non-D-I game counts (read-only)"

    def add_arguments(self, parser):
        parser.add_argument("--run-dir", required=True)
        parser.add_argument("--torvik-dir", required=True)
        parser.add_argument("--out-dir", required=True)

    def handle(self, *args, **o):
        from backtesting.scorecard import s2
        from backtesting.walkforward.run import ALL_SEASONS

        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        out = Path(o["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        meta = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                         cwd=Path(__file__).resolve().parent).stdout.strip()}
        z = np.load(Path(o["run_dir"]).expanduser() / "games_tuned.npz")
        M = {y: s2.matchup_season(y, z) for y in ALL_SEASONS}
        mt = s2.matchup_tables(M)
        self.stdout.write(f"matchup done; last-margin check max {max(r['last_margin_check'] for r in mt['per_season']):.2e}")
        D = s2.load_cb_seasons()
        lc = s2.loco(D)
        self.stdout.write("loco done")
        nd = s2.non_d1_counts(Path(o["torvik_dir"]).expanduser())
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        summary = {"meta": meta, "matchup": mt, "loco": lc, "non_d1": nd}
        (out / "summary.json").write_text(json.dumps(_j(summary), indent=1))
        (out / "matchup.md").write_text(self.md_matchup(mt, meta))
        (out / "loco.md").write_text(self.md_loco(lc, meta))
        (out / "non_d1.md").write_text(self.md_non_d1(nd, meta))
        self.stdout.write(f"Done: {out}")

    @staticmethod
    def _d(d, nd=3):
        return (f"{f3(d['delta'], nd)} (game SE {f3(d['se_game'], nd)}, block SE {f3(d['se_block'], nd)}); "
                f"model lower in {d['season_wins']}/{d['of']}")

    def md_matchup(self, T, meta):
        p = T["pooled"]
        L = ["# S2 (1): Matchup tool vs last season's rating and home court", "",
             f"Run {meta['started_utc']} at {meta['commit']}. The 1b-3 walk-forward per-game records "
             "(`games_tuned.npz`, commit 3a5f082): the matchup formula (`forecast_game_unrounded`; NCAA passes no "
             "OLS scale) on as-of ratings with the fold's as-of HCA and σ. Baselines on the same games and HCA: "
             "last season's final rating (margin and total), home court only (margin; its total is the constant "
             "league-average total to date).", "",
             f"## Pooled, 12 counted seasons", "",
             "| Forecaster | Games | MAE | RMSE | Bias | SU % | Brier | Log loss |", "|---|---|---|---|---|---|---|---|"]
        for f, n in (("model", "Matchup (as-of)"), ("last", "Last season's rating"), ("home", "Home court only")):
            s = p[f]
            L.append(f"| {n} | {s['n']} | {f3(s['mae'])} | {f3(s['rmse'])} | {s['bias']:+.2f} | {100 * s['su']:.1f} | "
                     f"{f3(s['brier'], 4)} | {f3(s['logloss'], 4)} |")
        L += ["", f"- Matchup minus last season: MAE {self._d(p['vs']['last']['mae'])}; Brier {self._d(p['vs']['last']['brier'], 4)}.",
              f"- Matchup minus home court: MAE {self._d(p['vs']['home']['mae'])}; Brier {self._d(p['vs']['home']['brier'], 4)}.", "",
              "Totals:", "", "| Forecaster | Games | Total MAE | Bias |", "|---|---|---|---|"]
        t = p["totals"]
        for k, n in (("model", "Matchup (as-of)"), ("model_on_last_games", "Matchup, games last season covers"),
                     ("last", "Last season's rating"), ("const", "Constant (league average to date)")):
            L.append(f"| {n} | {t[k]['n']} | {f3(t[k]['mae'])} | {t[k]['bias']:+.2f} |")
        L += ["", f"- Matchup minus last season, total MAE: {self._d(t['vs_last'])}.",
              f"- Matchup minus constant, total MAE: {self._d(t['vs_const'])}.", "",
              "## Per season", "",
              "| Season | Counted | Games | MAE M / last / home | Δ vs last (SE) | Brier M / last / home | Δ Brier vs last (SE) | Total MAE M / last / const | Total bias M / last |",
              "|---|---|---|---|---|---|---|---|---|"]
        for r in T["per_season"]:
            tt = r["totals"]
            L.append(f"| {r['season']} | {'yes' if r['counted'] else 'apart'} | {r['model']['n']} | "
                     f"{f3(r['model']['mae'])} / {f3(r['last']['mae'])} / {f3(r['home']['mae'])} | "
                     f"{f3(r['vs_last']['mae']['delta'])} ({f3(r['vs_last']['mae']['se_game'])}) | "
                     f"{f3(r['model']['brier'], 4)} / {f3(r['last']['brier'], 4)} / {f3(r['home']['brier'], 4)} | "
                     f"{f3(r['vs_last']['brier']['delta'], 4)} ({f3(r['vs_last']['brier']['se_game'], 4)}) | "
                     f"{f3(tt['model']['mae'], 2)} / {f3(tt['last']['mae'], 2)} / {f3(tt['const']['mae'], 2)} | "
                     f"{tt['model']['bias']:+.2f} / {tt['last']['bias']:+.2f} |")
        L += ["", "## By month (counted seasons; model and last on games last season covers)", "",
              "| Month | Games | MAE M / last / home | Brier M / last / home |", "|---|---|---|---|"]
        for r in T["by_month"]:
            L.append(f"| {r['month']} | {r['model']['n']} | {f3(r['model']['mae'])} / {f3(r['last']['mae'])} / {f3(r['home']['mae'])} | "
                     f"{f3(r['model']['brier'], 4)} / {f3(r['last']['brier'], 4)} / {f3(r['home']['brier'], 4)} |")
        L += ["", "## Live context", "", LIVE_N2, "",
              f"Check: last season's margin rebuilt here equals the 1b-3 record to "
              f"{max(r['last_margin_check'] for r in T['per_season']):.1e}."]
        return "\n".join(L) + "\n"

    def md_loco(self, R, meta):
        L = ["# S2 (2): Leave-one-champion-out: Crystal Ball, Trapezoid, Landscape title line", "",
             f"Run {meta['started_utc']} at {meta['commit']}. Local DB, Selection Sunday rows "
             "(`is_pre_tournament`), 2005–2026 without 2020: 21 seasons, 21 champions. Exempt: UConn 2011 and 2014.", "",
             "**Refit rule.** Each threshold is set as the shipped ones were: at the weakest training champion "
             "(non-exempt champions of the other seasons). One champion per season, so a held-out champion's season "
             "is judged with thresholds from the other 18 non-exempt champions; the exempt seasons use all 19.",
             "- z-score checks (win %, 3P %, AdjEM, eFG / FTR / REB / TOV margins, FFI, FT %): the lowest training "
             "champion z. Rank checks (title favorite, offense and defense rank, AP week 6): the worst training "
             "champion rank. WAB: the lowest training champion WAB per 32 games.",
             "- Balanced dominance: the AdjEM-z ≥ 2.50 branch stays fixed (a proxy, not champion-set); the AdjO / "
             "AdjD z bars are refit on the training champions that need that branch.",
             "- Trapezoid: the bottom quantile (`Q_BOT_EM`, 0.97 shipped) refit on a 0.0025 grid to the highest "
             "value with every training champion inside; the other shape constants stay fixed.",
             "- Landscape title line: the distance below the top-3 reference, refit to the largest training "
             "champion distance (4.6 shipped).",
             "- **A (strict):** the rule above, applied to today's data. Several shipped thresholds are looser than "
             "today's weakest champion (table at the end: title favorite top 22 vs #7), so A also removes that slack.",
             "- **B (slack kept):** each shipped threshold moves by as much as A's refit moves when the champion is "
             "left out; it moves only when that champion set the weakest value. B isolates the leave-one-out effect.", "",
             "**Baselines** flag the same number of teams in each season as the model under test: top-N "
             "pre-tournament AdjEM; top-K offense and top-K defense (rank by the worse of the two ranks, ties by "
             "AdjEM). The literal top-25-offense-and-top-25-defense rule is shown too (its own count).", "",
             f"Final Four rate counts {FINISHES}.", ""]
        names = {"crystal_ball": "Crystal Ball (all 15 checks)", "trapezoid": "Trapezoid", "landscape_title": "Landscape title line"}
        for key, title in names.items():
            L += [f"## {title}", "", "| Run | Rule | Champions flagged (all 21 / non-exempt 19) | Flagged per season mean (min–max) | Title rate | Final Four rate |",
                  "|---|---|---|---|---|---|"]
            for mode, mlab in (("loco", "A: leave-one-out, strict refit"), ("loco_keep_slack", "B: leave-one-out, shipped slack kept"),
                               ("in_sample", "in-sample (shipped)")):
                r = R["results"][key][mode]
                for k, lab in (("model", title.split(" (")[0]), ("top_adjem", "Top-N AdjEM"),
                               ("top_k_off_and_def", "Top-K off and def"), ("top25_off_and_def_literal", "Top-25 off and def (literal)")):
                    s = r[k]
                    L.append(f"| {mlab} | {lab} | {s['champions']} / {s['nonexempt_champions']} | "
                             f"{s['per_season_mean']:.2f} ({s['per_season_min']}–{s['per_season_max']}) | "
                             f"{f3(s['title_rate'])} ({s['champions']}/{s['flagged']}) | {f3(s['final_four_rate'])} ({s['final_four_teams']}/{s['flagged']}) |")
            L.append("")
        L += ["## Per champion, held out", "",
              "| Season | Champion | Crystal Ball A | Checks failed, A | Crystal Ball B | Checks failed, B | Trapezoid A / B (Q) | Landscape A / B (champion distance vs A line) |",
              "|---|---|---|---|---|---|---|---|"]
        for c in R["per_champion"]:
            io = lambda b: "in" if b else "OUT"  # noqa: E731
            L.append(f"| {c['season']} | {c['champion']}{' (exempt)' if c['exempt'] else ''} | {'pass' if c['crystal_ball'] else 'FAIL'} | "
                     f"{', '.join(c['failed_checks']) or '—'} | {'pass' if c['crystal_ball_b'] else 'FAIL'} | {', '.join(c['failed_checks_b']) or '—'} | "
                     f"{io(c['trapezoid'])} / {io(c['trapezoid_b'])} ({c['trap_q']:.4f} / {c['trap_q_b']:.4f}) | "
                     f"{io(c['landscape_title'])} / {io(c['landscape_title_b'])} ({c['champion_distance']:.2f} vs {c['landscape_delta']:.2f}) |")
        ff, cur = R["full_fit"], R["current"]
        L += ["", "## Refit on all 19 non-exempt champions vs shipped thresholds", "",
              "Rank checks are shown as ranks; WAB per 32 games; others as z.", "", "| Check | Shipped | Refit (all 19) |", "|---|---|---|"]
        for k in list(cur):
            a, b = cur[k], ff[k]
            if k in ("title_favorite", "off_rank", "def_rank", "ap_poll_week6"):
                a, b = -a, -b
            L.append(f"| {k} | {a:.4g} | {b:.4g} |")
        L.append(f"| landscape title delta | 4.6 | {R['landscape_full_delta']:.2f} |")
        return "\n".join(L) + "\n"

    def md_non_d1(self, rows, meta):
        L = ["# S2 (3): Non-D-I games per season, our DB vs Torvik's records, 2015–2026", "",
             f"Run {meta['started_utc']} at {meta['commit']}. Ours: final, played games in the local DB with exactly "
             "one D-I team. Torvik: in the file on or before the season's last game, each D-I team's W+L minus our "
             "D-I v D-I games for that team, summed. Torvik's W+L counts D-I games only through 2019 and every "
             "opponent from 2020, so from 2020 that sum estimates Torvik's non-D-I games (plus any D-I games our "
             "DB lacks); through 2019 it should be about 0. Counts only; no Torvik value.", "",
             "| Season | Torvik counts non-D-I | Our non-D-I games | Our D-I teams with one | Torvik W+L minus our D-I games | Teams above / below | Stored games_played minus our games |",
             "|---|---|---|---|---|---|---|"]
        for r in rows:
            L.append(f"| {r['season']} | {'yes' if r['torvik_counts_non_d1'] else 'no'} | {r['our_non_d1_games']} | {r['our_teams_with_non_d1']} | "
                     f"{r['torvik_minus_our_d1']} | {r['torvik_teams_with_excess']} / {r['torvik_teams_with_deficit']} | {r['stored_games_played_minus_our_all']} |")
        L += ["", "## Pages that show the overall record (all opponents)", "",
              "`TeamSeasonRatings.wins / losses / games_played` count every opponent (compute_adjusted_ratings, "
              "`season_records`: \"the displayed record\"). Missing non-D-I games make these records short.", "",
              "| Page / surface | Field | Source |", "|---|---|---|",
              "| Rankings table `/ncaa` (Record column, mobile meta line) | `record` | `RankingsSerializer.get_record` → TeamSeasonRatings wins-losses |",
              "| Team page header (`TeamHeader`, \"W-L (conf)\") and Overview snapshot \"Record\" | `record` | same serializer |",
              "| Team page Overview \"Projected record\" | `projected_record` | `team_schedule`: stored wins/losses + expected D-I wins + every remaining non-D-I game as a win |",
              "| Matchup page `/ncaa/matchup` (team cards) and matchup social slide | `record` | rankings rows (same field) |",
              "| Crystal Ball `/ncaa/viz/crystal-ball` (row record; the Win % check uses wins / games_played) | `record`, win % | TeamSeasonRatings |",
              "| Trapezoid `/ncaa/viz/trapezoid` and Landscape `/ncaa/viz/landscape` tooltips | `record` | TeamSeasonRatings wins-losses |",
              "| Cinderella `/ncaa/viz/cinderella` | `record` | `cinderella_views`: TeamSeasonRatings wins-losses |",
              "| Bracket `/ncaa/viz/bracket` and `VisualBracket` | `record` | `bracket_views`: TeamSeasonRatings wins-losses |",
              "| Power 30 API (`record`, `overall_record`; page removed 12-09) | overall wins-losses | `compute_power_rankings`: all final games in our DB |", "",
              "Also fed by `games_played`: the Crystal Ball WAB bar (scaled by games played, capped at 32) and the "
              "Win % check. D-I-only records: Power 30 `di_record`, résumé quadrants and splits (team Résumé tab)."]
        return "\n".join(L) + "\n"
