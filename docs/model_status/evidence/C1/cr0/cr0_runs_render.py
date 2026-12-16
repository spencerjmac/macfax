"""Render cr0_runs.md from the stored V0-2 reports (~/macfax-runs/cfb-v0/*/report.json) and cr0_reconcile.json."""
import json, sys
from pathlib import Path
RUNS = Path.home() / "macfax-runs/cfb-v0"
SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
Rc = json.load(open(SRC / "cr0_reconcile.json"))
NAMES = [("backtest", "A. narrow grid", "15:45", "`backtest.log`", "71 s"),
         ("backtest_kappa_ext", "B. κ-extended grid", "15:46", "`backtest_kappa_ext.log`", "58 s"),
         ("backtest_widened", "C. widened grid", "15:57", "`backtest_widened.log`", "121 s")]
rep = {n: json.load(open(RUNS / n / "report.json")) for n, *_ in NAMES}
f2 = lambda x: f"{x:.2f}"; f3 = lambda x: f"{x:.3f}"; f4 = lambda x: f"{x:.4f}"

L = ["# CR-0: every earlier CFB run, with commit and numbers", "",
     "Sources: `~/macfax-runs/cfb-v0/` (outside the repo; the reports were copied to `evidence/C1/` and `C2/` by MS-2b), `docs/model_status/C1.md, C2.md, C6.md`, `MS-1_findings.md`, and a re-run of the V0-2 harness here (`cr0/cr0_reconcile.py`, 0 network requests, `cr0_reconcile.json`). "
     "Times are local (UTC−7). Commits: `1820980` games layer (2026-12-08 15:30), `aa4f90e` L1 v0 with final constants (2026-12-08 15:59), `d6a513b` CFP projections (21:22), `5d93001` ratings page (21:53), `86144e5` MS-2c with C6 evidence (2026-12-12).", "",
     "## 1. Runs", "",
     "| # | Run | When | Code | Result |", "|---|---|---|---|---|"]
a, b, c = (rep[n] for n, *_ in NAMES)
def head(r):
    o, e, p = r["overall"], r["overall"]["elo"], r["paired"]["model_minus_elo"]
    return (f"LOYO pooled MAE {f3(o['model']['mae'])} vs Elo {f3(e['mae'])} ({p['d_mae']:+.3f} ± {p['se_mae']:.3f}); Brier {f4(o['model']['brier'])} vs {f4(e['brier'])}; "
            f"MAE wins {r['bar']['seasons_mae']}, Brier wins {r['bar']['seasons_brier']}; bar {'PASS' if r['bar']['pass'] else 'FAIL'}")
for i, (n, nm, t, log, dur) in enumerate(NAMES, 1):
    r = rep[n]
    g = r["grid"]
    L.append(f"| V0-2 {nm} | LOYO backtest on the {len(r['folds'])}-fold design | 2026-12-08 {t} ({dur}) | {('working tree before `aa4f90e`' if n != 'backtest_widened' else 'working tree, committed two minutes later as `aa4f90e` (its GRID is the committed one)')}; {log}; grid λ {g['lam']}, κ {g['kappa']}, cap {g['cap']}, λ_fcs {g['lam_fcs']} | {head(r)}; "
             f"full-sample best {r['proposed']['params']} at {r['proposed']['pooled_mae']:.4f} |")
L += ["| Refit | Full-sample best of run C = committed `L1_V0` | 2026-12-08 15:57-15:59 | `aa4f90e` `l1.py:38-42` | cap 100, λ 3, κ 0.7, λ_fcs 2; pooled MAE **12.819** over the 11 counted seasons (the same data the constants were chosen on) |",
      f"| Rate 2026 | `cfb_rate_l1` as of 2026-12-08 with the narrow run's proposed constants, then the final ones | 2026-12-08 15:47, 15:59 | `aa4f90e` | `l1-v0-proposed`: HFA 3.48, FCS level −34.3, Georgia +30.8; `l1-v0`: HFA 3.58, FCS −34.2, Georgia +29.1 (`rate_2026.log`, `rate_2026_final.log`). V0-6 (prod deploy, 2026-12-09) shows the same as-of 2026-12-08 ratings (`v0-6/rate.log`); V0-7 refreshed as of 2026-12-15, run 2026-12-14 (902 games, 238 teams, HFA 3.58, `v0-7/local_rate.log`) |",
      "| V0-3 | 2026 CFP projection | 2026-12-08 21:22 | `d6a513b` | Projection only, no accuracy figure (`v0-3/report.md`) |",
      "| C1 / C2 / C6 evidence | MS-1 verification and registry cards; C6-check (projected total on the V0-2 folds) | 2026-12-12 | `14583da`, `c962d12`, `86144e5` | C1: 12.87 vs 13.01, 9/11; C2: Failed (Brier 7/11, bar 8); C6: total MAE 13.44 vs over/under 12.95 (+0.49 ± 0.07), bias −0.12, 2 of 11 seasons won, no pre-set bar |",
      "| CR-0 | All-weeks as-of errors with `L1_V0` | 2026-12-15 | `57f3e5f` + this branch | `cr0_errors.md`: pooled 13.06 vs Elo 13.19, line 12.35 |", "",
      "## 2. Reconciling 12.85, 12.87 and 12.819 (and −0.16 vs −0.142)", "",
      "All of these are the same model scored on the same 3,413 pooled V0-2 eval games (FBS-v-FBS, week ≥ 10, conference title, postseason; 11 seasons, 2020 excluded). They differ in **how the constants were chosen**:", "",
      "| Figure | What it is | Source | MAE | Model − Elo MAE |", "|---|---|---|---|---|"]
pa, pc = a["paired"]["model_minus_elo"], c["paired"]["model_minus_elo"]
L += [f"| **12.85** | Narrow grid, constants picked per held-out season on the other 10 (LOYO) | run A, `C1/backtest_narrow_report.md`; registry value | {a['overall']['model']['mae']:.4f} | {pa['d_mae']:+.3f} ± {pa['se_mae']:.3f} |",
      f"| **12.87** | Widened grid, same LOYO design | run C and run B (identical fold choices), `C1/backtest_widened_report.md`; C1 card | {c['overall']['model']['mae']:.4f} | {pc['d_mae']:+.3f} ± {pc['se_mae']:.3f} |",
      f"| **12.822** | Narrow grid, best single constant over all 11 seasons (λ 2, κ 0.7, λ_fcs 2): in-sample | run A `proposed` | {a['proposed']['pooled_mae']:.4f} | – |",
      f"| **12.819** | Widened grid, best single constant over all 11 seasons = committed `L1_V0` (λ 3, κ 0.7, λ_fcs 2, cap 100): in-sample | run C `proposed`, `l1.py:38`; re-run here with `L1_V0` on every season: {Rc['fixed_L1_V0']['mae_counted']:.4f} | {Rc['fixed_L1_V0']['mae_counted']:.4f} | {Rc['fixed_vs_elo']['fixed_minus_elo_per_game_mean']:+.3f} ± {Rc['fixed_vs_elo']['se']:.3f} (against the in-fold-mapped Elo, 13.012) |", "",
      "- **12.85 vs 12.87 is the grid, not an error.** Run A's grid stops at κ 0.85 and has no λ 3; its held-out picks (mostly λ 2, κ 0.7/0.85) score 12.8497. Run C adds κ 0.95/1.0 and λ 3; the fold picks move to cap 35 / κ 1.0 in four seasons and λ 3 / κ 0.7 in the rest, and the held-out MAE is 12.8692 (+0.020). Run B's grid (λ ≤ 4, κ ≥ 0.7) gives the same 12.8692 because it picks the same folds as C. The registry's 12.85 / −0.16 ± 0.06 is run A; the C1 card's 12.87 / −0.142 ± 0.054 is run C. MS-1 finding 14 already says this.",
      "- **12.819 is not a held-out number.** It is the single committed constant evaluated on the games it was chosen on. The comment at `l1.py:38-41` quotes 12.819 as the refit and 12.87 as the LOYO figure; both are right and they measure different things. The honest claim vs Elo is held-out: −0.142 ± 0.054 (run C) or −0.162 ± 0.058 (run A). In-sample with the committed constants: −0.193 ± 0.051.",
      "- **The reproduction is exact.** Re-running the harness's chain with each run's per-fold constants reproduces its stored `model_pred` with max |difference| " + ", ".join(f"{Rc[n]['max_abs_diff_vs_stored_model_pred']:.1e} ({nm})" for n, nm, *_ in NAMES) + f"; pooled MAEs {', '.join(f'{Rc[n]['reproduced_fold_mae']:.4f}' for n, *_ in NAMES)}.",
      f"- With 2020 added (run C): 12.84 held-out; 2020 alone {c['season_2020']['model']['mae']:.2f} vs Elo {c['season_2020']['elo']['mae']:.2f}.",
      f"- **The objective is flat.** The 8 best grid points of run C (pooled MAE over the 11 seasons): " + "; ".join(f"λ {t['params']['lam']:g} κ {t['params']['kappa']:g} λ_fcs {t['params']['lam_fcs']:g} cap {t['params']['cap']:g} = {t['pooled_mae']:.4f}" for t in Rc['widened_top']) + f". The spread is {Rc['widened_top'][-1]['pooled_mae'] - Rc['widened_top'][0]['pooled_mae']:.4f} MAE, a tenth of one standard error of the Elo comparison. The committed point (first) beats the second by 0.0003.", "",
      "### Fold constants chosen (held-out season: cap/λ/κ/λ_fcs)", "",
      "| Season | A narrow | B κ-extended | C widened |", "|---|---|---|---|"]
for y in range(2014, 2026):
    cells = []
    for n, *_ in NAMES:
        p = rep[n]["folds"][str(y)]["params"]
        cells.append(f"{p['cap']:g}/{p['lam']:g}/{p['kappa']:g}/{p['lam_fcs']:g}")
    L.append(f"| {y}{' (not counted)' if y == 2020 else ''} | " + " | ".join(cells) + " |")
L += ["", "## 3. Per-season numbers (run C, held-out, V0-2 eval set)", "",
      "| Season | n | MAE L1 | MAE Elo | MAE line | Brier L1 | Brier Elo | σ | HFA (season-final fit, fold constants) |", "|---|---|---|---|---|---|---|---|---|"]
for y in range(2014, 2026):
    r = c["per_season"][str(y)]
    L.append(f"| {y}{' (not counted)' if y == 2020 else ''} | {r['model']['n']} | {f2(r['model']['mae'])} | {f2(r['elo']['mae'])} | {f2(r['line_subset']['line']['mae'])} | "
             f"{f4(r['model']['brier'])} | {f4(r['elo']['brier'])} | {c['folds'][str(y)]['sigma']:.2f} | {c['folds'][str(y)]['hfa_final']:.2f} |")
o = c["overall"]
L += [f"| **Pooled (11)** | {o['model']['n']} | {f2(o['model']['mae'])} | {f2(o['elo']['mae'])} | {f2(o['line_subset']['line']['mae'])} | {f4(o['model']['brier'])} | {f4(o['elo']['brier'])} | | |", "",
      f"Closing line {o['line_subset']['line']['mae']:.2f}; L1 − line MAE {c['paired']['model_minus_line']['d_mae']:+.3f} ± {c['paired']['model_minus_line']['se_mae']:.3f}. Brier model − Elo {c['paired']['model_minus_elo']['d_brier']:+.4f} ± {c['paired']['model_minus_elo']['se_brier']:.4f}; seasons L1 beats Elo on MAE: {c['wins_mae']}; on Brier: {c['wins_brier']}.", "",
      "Calibration, run C (equal-count deciles, predicted / observed): " + "; ".join(f"{d['pred']:.3f}/{d['obs']:.3f}" for d in c["calibration"]["equal_count"]) + f". Max |gap| {max(abs(d['gap']) for d in c['calibration']['equal_count']):.3f} (bar 0.05).", "",
      "## 4. How the earlier runs differ from CR-0", "",
      "| | V0-2 (runs A-C) | CR-0 |", "|---|---|---|",
      "| Games scored | 3,717 FBS-v-FBS (3,413 pooled): week ≥ 10, conference title, postseason | every completed game with an FBS team, 10,373 (9,085 FBS-v-FBS; 8,551 pooled) |",
      "| Constants | per-fold, chosen on the other seasons' eval games | `L1_V0` fixed, chosen in-sample on the V0-2 set |",
      "| Tuning objective | MAE on the V0-2 eval games only | none here; weeks 0-9 were never in any objective |",
      "| Elo mapping | OLS on the training seasons' eval games | OLS on the training seasons' FBS-v-FBS games, every week |",
      "| Closing line | consensus else provider median (CFBD cache) | same rule, same cache |", "",
      "## 5. Things to know when quoting these", "",
      "- The C6 table (`C6.md`) uses the V0-2 folds and eval games; its margin half is run C.",
      "- `cfb_backtest_l1.py` was run from an uncommitted working tree for A and B; run C is the committed GRID. All three reproduce exactly under the committed code.",
      "- The 2026 stored ratings (`l1-v0`, as-of 2026-12-08 and 2026-12-15) use the committed constants; no accuracy number exists for them yet (C3, C6 grade on the 2026-27 results).",
      "- No CFBD request was made by CR-0 (`requests_made` 0 in `cr0_errors.py` and `cr0_reconcile.py`, 25 cache hits each; `cr0_census.py` does not touch CFBD)."]
(OUT / "cr0_runs.md").write_text("\n".join(L) + "\n")
print("ok")
