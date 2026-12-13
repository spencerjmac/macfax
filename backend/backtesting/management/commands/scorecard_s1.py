"""
Scorecard S1 (read-only): AdjEM vs Torvik, Four Factor Index weights vs Dean Oliver's, WAB vs Torvik WAB.
See backtesting/scorecard/s1.py. Torvik bundles are read from --torvik-dir (outside the repo); the 1b-3 per-game
records from --run-dir. Writes summary.json and three reports under --out-dir; no Torvik value is written to
the reports or the summary (only statistics computed over all games or teams).

    python manage.py scorecard_s1 --torvik-dir ~/Workspace/macfax-runs/scorecard-s1/torvik_raw \
        --run-dir ~/Workspace/macfax-runs/n1-walkforward/run1 --out-dir ~/Workspace/macfax-runs/scorecard-s1/run1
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


def _j(o):
    if isinstance(o, dict):
        return {str(k): _j(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_j(v) for v in o]
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return None if math.isnan(v) else v
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def f3(v, nd=3):
    return "—" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:.{nd}f}"


class Command(BaseCommand):
    help = "Scorecard S1: NCAA AdjEM, FFI weights and WAB against Torvik / Dean Oliver (read-only)"

    def add_arguments(self, parser):
        parser.add_argument("--torvik-dir", required=True)
        parser.add_argument("--run-dir", required=True)
        parser.add_argument("--out-dir", required=True)

    def handle(self, *args, **o):
        from backtesting.scorecard import s1
        from backtesting.walkforward.run import ALL_SEASONS, COUNTED

        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        tdir, rdir = Path(o["torvik_dir"]).expanduser(), Path(o["run_dir"]).expanduser()
        out = Path(o["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        log = self.stdout.write
        meta = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                         cwd=Path(__file__).resolve().parent).stdout.strip(),
                "run_dir": str(rdir), "games_file": "games_tuned.npz (1b-3, commit 3a5f082)"}

        z = np.load(rdir / "games_tuned.npz")
        S = {}
        for y in ALL_SEASONS:
            s = s1.load_adjem_season(y, rdir, tdir, z)
            s["zd"], s["ffi_ok"] = s1.four_factor_asof(y, s["ids"], s["ev"])
            del s["ev"], s["ids"]
            S[y] = s
            c = s["coverage"]
            log(f"{y}: {c['games']} games, Torvik covers {c['covered']} (files {c['first_file']}..{c['last_file']}); "
                f"four factors cover {int(s['ffi_ok'].sum())}; record check equal {s['record_check']['equal']:.3f}, "
                f"Torvik ahead {s['record_check']['torvik_more']:.4f}, excess falls {s['record_check']['excess_falls']:.4f}")

        # (1) AdjEM vs Torvik
        fit = s1.adjem_records(S, treatment="fit")
        asof = s1.adjem_records(S, treatment="asof")
        adj = {"fit": s1.adjem_tables(S, fit), "asof": s1.adjem_tables(S, asof)}
        # published 1b-3 numbers on the covered games (as-of HCA, sigma from 1b-3), for reference
        pub = {}
        for y in COUNTED:
            m = S[y]["covered"]
            pub[y] = (S[y]["model_published"][m], S[y]["model_published_p"][m])
        acts = np.concatenate([S[y]["act"][S[y]["covered"]] for y in COUNTED])
        adj["model_1b3_on_covered"] = s1.summarise(np.concatenate([pub[y][0] for y in COUNTED]),
                                                   np.concatenate([pub[y][1] for y in COUNTED]), acts)
        adj["coverage"] = {y: {**S[y]["coverage"], "record_check": S[y]["record_check"]} for y in ALL_SEASONS}

        # (2) FFI weights
        for y in ALL_SEASONS:
            S[y]["covered_ffi"] = S[y]["ffi_ok"]
        ffi = s1.ffi_records(S)
        Sf = {y: {**S[y], "covered": S[y]["ffi_ok"]} for y in ALL_SEASONS}
        ffi_tab = s1.adjem_tables(Sf, ffi, forecasters=("ours", "oliver", "fitted", "adjem"), a="ours", b="oliver")
        extra = {}
        for a, b in (("ours", "fitted"), ("oliver", "fitted"), ("ours", "adjem")):
            dm, db = [], []
            for y in COUNTED:
                act = Sf[y]["act"][Sf[y]["covered"]]
                la, lb = s1.losses(*ffi["recs"][y][a], act), s1.losses(*ffi["recs"][y][b], act)
                dm.append((y, la["abs"] - lb["abs"])); db.append((y, la["brier"] - lb["brier"]))
            extra[f"{a}_minus_{b}"] = {"mae": s1.paired(dm), "brier": s1.paired(db)}
        b_all = {}
        for y in ALL_SEASONS:
            c = ffi["consts"][y]["fitted"]["coef"][:4]
            b_all[y] = [v / sum(c) for v in c]
        ffi_out = {"tables": ffi_tab, "extra": extra, "fitted_weight_shares": b_all,
                   "coverage": {y: {"games": int(len(S[y]["act"])), "covered": int(S[y]["ffi_ok"].sum())}
                                for y in ALL_SEASONS}}

        # (3) WAB
        wab = s1.wab_part(tdir)

        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        summary = {"meta": meta, "adjem": adj, "ffi": ffi_out, "wab": wab}
        (out / "summary.json").write_text(json.dumps(_j(summary), indent=1))
        (out / "adjem_vs_torvik.md").write_text(self.md_adjem(adj, meta, COUNTED, ALL_SEASONS))
        (out / "ffi_vs_oliver.md").write_text(self.md_ffi(ffi_out, meta, COUNTED, ALL_SEASONS))
        (out / "wab_vs_torvik.md").write_text(self.md_wab(wab, meta))
        log(f"Done: {out}")

    # ── reports ───────────────────────────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _cmp_line(d, nd=3):
        return (f"{f3(d['delta'], nd)} (game SE {f3(d['se_game'], nd)}, block SE {f3(d['se_block'], nd)}); "
                f"lower in {d['season_wins']}/{d['of']} seasons")

    def md_adjem(self, adj, meta, COUNTED, ALL):
        L = ["# S1 (1): MacFax AdjEM vs Torvik, walk-forward games", "",
             f"Run {meta['started_utc']} at {meta['commit']}. Games and model margins: 1b-3 `{meta['games_file']}`. "
             "Torvik: daily team-rating bundles, file dated D−1 for a game on D. Summaries only; no Torvik value.", "",
             "Both forecasters use the same formula (`forecast_game_unrounded`: harmonic-mean pace, "
             "adj_o·opp_adj_d/avg; Torvik's avg = that day's mean of adjoe and adjde over its file). "
             "Games compared: those Torvik covers (its first file of the season can start late; see coverage).", ""]
        for key, title in (("fit", "Primary: HCA and σ fitted per forecaster per fold"),
                           ("asof", "Check: the 1b-3 as-of daily HCA for both; σ per forecaster per fold")):
            t = adj[key]
            p = t["pooled"]
            L += [f"## {title}", "", f"Pooled over the {len(COUNTED)} counted seasons, {p['model']['n']} games.", "",
                  "| Forecaster | MAE | RMSE | Bias | SU % | Brier | Log loss |", "|---|---|---|---|---|---|---|"]
            for f, name in (("model", "MacFax (as-of)"), ("torvik", "Torvik (as-of)")):
                s = p[f]
                L.append(f"| {name} | {f3(s['mae'])} | {f3(s['rmse'])} | {s['bias']:+.2f} | {100 * s['su']:.1f} | "
                         f"{f3(s['brier'], 4)} | {f3(s['logloss'], 4)} |")
            L += ["", f"MacFax minus Torvik: MAE {self._cmp_line(p['d_mae'])}; Brier {self._cmp_line(p['d_brier'], 4)}.",
                  "", "| Season | Counted | Games | MacFax MAE | Torvik MAE | Δ MAE (SE) | MacFax Brier | Torvik Brier | Δ Brier (SE) | HCA M / T | σ M / T |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
            for r in t["per_season"]:
                m, tt = r["model"], r["torvik"]
                c = r["consts"]
                hca = (f"{c['model']['hca']:.2f} / {c['torvik']['hca']:.2f}" if key == "fit" else "as-of")
                L.append(f"| {r['season']} | {'yes' if r['counted'] else 'apart'} | {m['n']} | {f3(m['mae'])} | {f3(tt['mae'])} | "
                         f"{f3(r['d_mae']['delta'])} ({f3(r['d_mae']['se_game'])}) | {f3(m['brier'], 4)} | {f3(tt['brier'], 4)} | "
                         f"{f3(r['d_brier']['delta'], 4)} ({f3(r['d_brier']['se_game'], 4)}) | {hca} | "
                         f"{c['model']['sigma']:.2f} / {c['torvik']['sigma']:.2f} |")
            L += ["", "By month, pooled counted seasons:", "", "| Month | Games | MacFax MAE | Torvik MAE | Δ MAE (game SE, block SE) | MacFax Brier | Torvik Brier |",
                  "|---|---|---|---|---|---|---|"]
            for r in t["by_month"]:
                if not r["model"]["n"]:
                    continue
                d = r["d_mae"]
                L.append(f"| {r['month']} | {r['model']['n']} | {f3(r['model']['mae'])} | {f3(r['torvik']['mae'])} | "
                         f"{f3(d['delta'])} ({f3(d['se_game'])}, {f3(d['se_block'])}) | {f3(r['model']['brier'], 4)} | {f3(r['torvik']['brier'], 4)} |")
            L.append("")
        ref = adj["model_1b3_on_covered"]
        L += [f"Reference: the 1b-3 published model forecasts on the same covered games: MAE {f3(ref['mae'])}, "
              f"Brier {f3(ref['brier'], 4)}.", "", "## Coverage and as-of check", "",
              "Record check: in each Torvik file used, a team's W+L against our final, played games (any opponent) "
              "dated on or before that file's date. Torvik ahead = games our DB lacks (non-D-I opponents, real games "
              "stored 0-0) or games a file knew too early. The second leaves an excess that later falls as our count "
              "catches up; `Excess falls` is the share of (team, consecutive file) steps where it drops.", "",
              "| Season | Games | Torvik covers | First / last file | Files | Torvik names not D-I here | Our D-I teams not in Torvik | Record equal | Torvik ahead | Ahead by ≥2 | Torvik behind | Excess falls |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for y in ALL:
            c = adj["coverage"][y]
            r = c["record_check"]
            L.append(f"| {y} | {c['games']} | {c['covered']} | {c['first_file']} / {c['last_file']} | {c['files']} | "
                     f"{c['torvik_names_not_in_our_d1']} | {c['our_d1_teams_not_in_torvik']} | {f3(r['equal'])} | "
                     f"{f3(r['torvik_more'], 4)} | {f3(r['torvik_more_by_2plus'], 4)} | {f3(r['torvik_fewer'], 4)} | {f3(r['excess_falls'], 4)} |")
        return "\n".join(L) + "\n"

    def md_ffi(self, F, meta, COUNTED, ALL):
        t = F["tables"]
        p = t["pooled"]
        L = ["# S1 (2): Team Four Factor Index weights vs Dean Oliver's", "",
             f"Run {meta['started_utc']} at {meta['commit']}. Same games as the N1 walk-forward (1b-3), restricted to "
             "games where both teams have a both-box game before the game day.", "",
             "Index = w · z, where z holds the as-of raw margins through D−1 (eFG margin, TOV edge, REB edge, FTR margin, "
             "as `compute_team_metrics`), z-scored across D-I that day (population SD, as `compute_four_factor_index`). "
             "This is the formula of `ffi_raw`; the adjusted margins behind `ffi_adj` were not rebuilt as-of. "
             "Forecast margin = β·(index_home − index_away) + H·home; β, H and σ fitted per fold (leave one season out "
             "over the 12 counted seasons; 2012, 2013, 2021 use all 12).", "",
             "- **Ours:** 0.47 / 0.24 / 0.21 / 0.08 (`ncaa.constants.FOUR_FACTOR_WEIGHTS`).",
             "- **Oliver:** 0.40 / 0.25 / 0.20 / 0.15.",
             "- **Fitted (reference):** the four z-differences as free coefficients, per fold.",
             "- **AdjEM (reference):** the walk-forward model's neutral margin + fitted H, same games.", "",
             f"Pooled, {p['ours']['n']} games:", "",
             "| Forecaster | MAE | RMSE | SU % | Brier | Log loss |", "|---|---|---|---|---|---|"]
        for f, name in (("ours", "FFI, our weights"), ("oliver", "FFI, Oliver weights"), ("fitted", "Four factors, fitted"),
                        ("adjem", "AdjEM (as-of)")):
            s = p[f]
            L.append(f"| {name} | {f3(s['mae'])} | {f3(s['rmse'])} | {100 * s['su']:.1f} | {f3(s['brier'], 4)} | {f3(s['logloss'], 4)} |")
        L += ["", f"**Ours minus Oliver:** MAE {self._cmp_line(p['d_mae'])}; Brier {self._cmp_line(p['d_brier'], 4)}.", ""]
        for k, lab in (("ours_minus_fitted", "Ours minus fitted"), ("oliver_minus_fitted", "Oliver minus fitted"),
                       ("ours_minus_adjem", "Ours minus AdjEM")):
            e = F["extra"][k]
            L.append(f"- {lab}: MAE {self._cmp_line(e['mae'])}; Brier {self._cmp_line(e['brier'], 4)}.")
        L += ["", "| Season | Counted | Games covered / all | Ours MAE | Oliver MAE | Δ MAE (SE) | Ours Brier | Oliver Brier | Δ Brier (SE) | Fitted MAE | AdjEM MAE |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in t["per_season"]:
            y = r["season"]
            c = F["coverage"][y]
            L.append(f"| {y} | {'yes' if r['counted'] else 'apart'} | {c['covered']} / {c['games']} | {f3(r['ours']['mae'])} | {f3(r['oliver']['mae'])} | "
                     f"{f3(r['d_mae']['delta'])} ({f3(r['d_mae']['se_game'])}) | {f3(r['ours']['brier'], 4)} | {f3(r['oliver']['brier'], 4)} | "
                     f"{f3(r['d_brier']['delta'], 4)} ({f3(r['d_brier']['se_game'], 4)}) | {f3(r['fitted']['mae'])} | {f3(r['adjem']['mae'])} |")
        L += ["", "By month (pooled counted seasons):", "", "| Month | Games | Ours MAE | Oliver MAE | Δ (game SE, block SE) |", "|---|---|---|---|---|"]
        for r in t["by_month"]:
            if r["ours"]["n"]:
                d = r["d_mae"]
                L.append(f"| {r['month']} | {r['ours']['n']} | {f3(r['ours']['mae'])} | {f3(r['oliver']['mae'])} | {f3(d['delta'])} ({f3(d['se_game'])}, {f3(d['se_block'])}) |")
        L += ["", "Fitted coefficients as shares of their sum (eFG / TOV / REB / FTR), by held-out season:", "",
              "| Season | eFG | TOV | REB | FTR |", "|---|---|---|---|---|"]
        for y in ALL:
            w = F["fitted_weight_shares"][y]
            L.append(f"| {y} | {w[0]:.3f} | {w[1]:.3f} | {w[2]:.3f} | {w[3]:.3f} |")
        return "\n".join(L) + "\n"

    def md_wab(self, W, meta):
        L = ["# S1 (3): MacFax WAB vs Torvik WAB, 2019–2026", "",
             f"Run {meta['started_utc']} at {meta['commit']}. MacFax: stored `TeamSeasonRatings.wab` (local DB), full "
             "season and pre-tournament rows. Torvik: the season's last daily file, and the file dated Selection Sunday "
             "(it includes that day's games). Summaries only; no Torvik value.", "",
             "Bubbles differ: ours is the #45 team by our ratings; Torvik's is his own. Agreement is about order "
             "more than level.", "", "## Agreement", "",
             "| Season | When | Teams | Pearson | Spearman | Mean abs Δ | Mean Δ (ours − T) | SD ratio | Top 25 / 50 / 68 overlap | Rank MAD, top 60 of either |",
             "|---|---|---|---|---|---|---|---|---|---|"]
        for r in W["seasons"]:
            for key, when in (("final", "season's end"), ("selection_sunday_agreement", "Selection Sunday")):
                a = r[key]
                L.append(f"| {r['season']} | {when} | {a['n']} | {f3(a['pearson'])} | {f3(a['spearman'])} | {f3(a['mean_abs_diff'], 2)} | "
                         f"{a['mean_diff_ours_minus_torvik']:+.2f} | {f3(a['sd_ratio_ours_over_torvik'], 2)} | "
                         f"{a['top25_overlap']} / {a['top50_overlap']} / {a['top68_overlap']} | {f3(a['rank_mad_top60_either'], 1)} |")
        L += ["", "## At-large prediction (Selection Sunday values)", "",
              "Pool: that season's D-I teams minus automatic bids and teams in `ineligible.csv`. Each metric picks its top "
              "N, N = the season's at-large count from `seed_lists.csv`. NET (Selection Sunday, "
              "`net_selection_sunday.csv`) shown as the committee's own tool. AUC: share of (selected, not selected) "
              "pairs the metric orders correctly.", "",
              "| Season | Pool | At-large | Ours hits | Torvik hits | NET hits | Ours AUC | Torvik AUC | NET AUC | Lowest selected rank O / T / NET |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for r in W["seasons"]:
            a = r["at_large"]
            if not a["tournament"]:
                L.append(f"| {r['season']} | — | no tournament | | | | | | | |")
                continue
            o, t, n = a["ours_wab"], a["torvik_wab"], a["net"]
            L.append(f"| {r['season']} | {a['pool']} | {a['at_large']} | {o['hits']} | {t['hits']} | {n['hits'] if n['covered'] else '—'} | "
                     f"{f3(o['auc'])} | {f3(t['auc'])} | {f3(n['auc']) if n['covered'] else '—'} | "
                     f"{o['lowest_selected_rank']} / {t['lowest_selected_rank']} / {n['lowest_selected_rank'] if n['covered'] else '—'} |")
        p = W["pooled"]
        L += ["", "Pooled: " + "; ".join(
            f"{lab} {p[k]['hits']}/{p[k]['of']} (mean AUC {f3(p[k]['mean_auc'])}, {p[k]['seasons']} seasons)"
            for k, lab in (("ours_wab", "ours"), ("torvik_wab", "Torvik"), ("net", "NET"))) + ".",
              f"Ours minus Torvik hits by season: {p['ours_minus_torvik_hits_by_season']}.", "",
              "Record check, Selection Sunday and final files (Torvik W+L vs our final games, any opponent, through "
              "the file date; share equal / Torvik ahead / excess falls from the first file to the second): " + "; ".join(
                  f"{r['season']} {r['record_check']['equal']:.3f} / {r['record_check']['torvik_more']:.3f} / "
                  f"{r['record_check']['excess_falls']:.3f}" for r in W["seasons"]) + ".",
              "", "Files used: " + "; ".join(f"{r['season']} SS {r['torvik_ss_file']}, final {r['torvik_last_file']}"
                                             for r in W["seasons"]) + "."]
        return "\n".join(L) + "\n"
