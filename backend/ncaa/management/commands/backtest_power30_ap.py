"""
Management command: backtest_power30_ap
Power 30 v2 step 1 (research only, no DB writes): a résumé + AdjEM blend scored against the AP poll.

At every AP poll date from mid-December (the first poll whose as-of Sunday is on or after Dec 12) to
Selection Sunday, for each season with a committee seed list:
  S = w z(résumé pillar) + (1 - w) z(power pillar), w = 0, 0.1, ..., 1, plus time-varying w rising linearly
  from w_start (first poll date) to w_end (Selection Sunday), w_start < w_end on the same grid.
Inputs are the v1 as-of inputs from backtest_power30's cache (C uncapped, SOR rank 25, GV rank 5, bubble 61,
pool 100, weights .35/.30/.35). Tests and selection: ncaa.analytics.power30_ap and the report itself.

Usage:
    python manage.py backtest_power30_ap --out-dir ~/macfax-runs/power30v2/step1
"""

import csv
import hashlib
import json
import os
import time
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import mean

import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ncaa.analytics.power30 import build_power30, head_to_head
from ncaa.analytics.power30_ap import (ap_positions, blend_positions, final_verdict, med, prediction,
                                      ramp_weight, week_deltas, zscores)
from ncaa.management.commands.backtest_power30 import (COMMITTEE_DIR, Command as Backtest, code_hash, commit_sha,
                                                       global_fingerprint, season_fingerprint)
from ncaa.models import Game, Season, Team

AP_FILE = Path(settings.BASE_DIR) / "ncaa" / "data" / "ap" / "ap_polls.csv"
GRID = [round(i / 10, 1) for i in range(11)]
AP = "AP"
TOP = 30
TOP_N = 40


def static(w):
    return f"w={w:.1f}"


def ramp(a, b):
    return f"ramp {a:.1f}→{b:.1f}"


CANDIDATES = [(static(w), w, w) for w in GRID] + [(ramp(a, b), a, b) for a in GRID for b in GRID if a < b]


def window_start(season_year: int) -> date:
    return date(season_year - 1, 12, 12)


class Command(BaseCommand):
    help = "Power 30 v2 step 1: résumé + AdjEM blends against the AP poll (no DB writes)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--seasons", default="", help="Default: every season in the seed lists")
        parser.add_argument("--ap-file", default=str(AP_FILE))
        parser.add_argument("--seed-file", default=str(COMMITTEE_DIR / "seed_lists.csv"))
        parser.add_argument("--cache-dir", default=os.path.expanduser("~/.cache/macfax/power30"))
        parser.add_argument("--refresh", action="store_true")
        parser.add_argument("--taus", default="0.15,0.30,0.45", help="Head-to-head gap limits to test")
        parser.add_argument("--inputs-only", action="store_true", help="Solve/cache the inputs and stop")

    def handle(self, *args, **opt):
        t0 = time.time()
        out = Path(os.path.expanduser(opt["out_dir"]))
        out.mkdir(parents=True, exist_ok=True)
        seeds_all = defaultdict(dict)
        for r in csv.DictReader(open(opt["seed_file"])):
            if int(r["overall_seed"]) <= TOP_N:
                seeds_all[int(r["season"])][int(r["team_id"])] = int(r["overall_seed"])
        years = [int(y) for y in opt["seasons"].split(",") if y] or sorted(seeds_all)
        polls = defaultdict(lambda: defaultdict(list))
        for r in csv.DictReader(open(opt["ap_file"])):
            polls[int(r["season"])][date.fromisoformat(r["as_of"])].append(r)
        seasons = {s.year: s for s in Season.objects.filter(year__in=years)}

        dates = {}
        for y in years:
            ss = seasons[y].selection_sunday_date
            ds = sorted(d for d in polls[y] if window_start(y) <= d <= ss)
            if not ds or ds[-1] != ss:
                raise CommandError(f"{y}: no AP poll as of Selection Sunday {ss} (window {ds[:1]}..{ds[-1:]})")
            dates[y] = ds

        bt = Backtest(stdout=self.stdout, stderr=self.stderr)
        bt.code, bt.hits, bt.misses = code_hash(), 0, 0
        iopt = {"margin_cap": 1000.0, "sor_rank": 25, "gv_rank": 5, "bubble_rank": None,
                "cache_dir": os.path.expanduser(opt["cache_dir"]), "refresh": opt["refresh"]}
        glob = global_fingerprint()
        fps = {y: hashlib.sha256((season_fingerprint(seasons[y]) + glob).encode()).hexdigest() for y in years}
        data_fp = hashlib.sha256("".join(fps[y] for y in years).encode()).hexdigest()[:16]

        base = {}      # (y, d) -> {"zr", "zp", "pool", "wins", "listed", "ap", "n_listed"}
        for y in years:
            for d in dates[y]:
                inp = bt._inputs(seasons[y], d, fps[y], iopt)
                rows, _ = build_power30(inp["teams"], inp["wins"], pool_size=100, w_resume=1.0, tau=0.0)
                pool = [r["team_id"] for r in rows if r["in_pool"]]
                zr = zscores({r["team_id"]: r["resume_score"] for r in rows}, pool)
                zp = zscores({r["team_id"]: r["power_score"] for r in rows}, pool)
                ap = ap_positions(polls[y][d])
                base[(y, d)] = {"zr": zr, "zp": zp, "pool": set(pool), "wins": inp["wins"], "ap": ap,
                                "n_listed": len(ap), "listed": set(ap)}
            self.stdout.write(f"{y}: {len(dates[y])} dates  ({bt.hits} cached, {bt.misses} solved, "
                              f"{time.time() - t0:.0f}s)")
        if opt["inputs_only"]:
            return

        games = defaultdict(list)    # y -> [(date, winner, loser)]
        for y in years:
            for d, h, a, hs, as_ in Game.objects.filter(season_year=y, status="final", home_score__isnull=False,
                                                       away_score__isnull=False).values_list(
                    "game_date", "home_team_id", "away_team_id", "home_score", "away_score"):
                if hs != as_:                         # 0-0 rows are canceled games
                    games[y].append((d, h, a) if hs > as_ else (d, a, h))

        def weight(y, d, a, b):
            ds = dates[y]
            frac = (d - ds[0]).days / max(1, (ds[-1] - ds[0]).days)
            return ramp_weight(frac, a, b)

        # positions per (y, d): every candidate + AP
        pos = {}
        for (y, d), b in base.items():
            p = {name: blend_positions(b["zr"], b["zp"], weight(y, d, a, e)) for name, a, e in CANDIDATES}
            p[AP] = b["ap"]
            pos[(y, d)] = p

        names = [c[0] for c in CANDIDATES] + [AP]
        M = self._metrics(years, dates, base, pos, games, names)

        sel = self._select(years, M, names)
        h2h = self._h2h(years, dates, base, games, sel, opt)
        stamp = {"commit": commit_sha(), "data_fingerprint": data_fp, "code_hash": bt.code[:16],
                 "cache": f"{bt.hits} hits, {bt.misses} solved ({iopt['cache_dir']})",
                 "runtime_s": round(time.time() - t0, 1)}
        end_fp = hashlib.sha256("".join(hashlib.sha256((season_fingerprint(seasons[y]) + global_fingerprint())
                                                       .encode()).hexdigest() for y in years).encode()).hexdigest()[:16]
        self._write(out, stamp, years, dates, base, M, sel, h2h, names)
        if end_fp != data_fp:
            msg = f"WARNING: data changed during the run ({data_fp} -> {end_fp}); rerun."
            with open(out / "report.md", "a") as fh:
                fh.write("\n" + msg + "\n")
            self.stderr.write(msg)
        self.stdout.write(f"commit {stamp['commit']}  data {data_fp}  -> {out}")

    # ------------------------------------------------------------------ metrics
    def _metrics(self, years, dates, base, pos, games, names):
        """Per (name, season): pred7 [pts, n], ros [pts, n], rho [per date], rho_c [per date], deltas,
        deltas_c, plus per-date rows for the CSV."""
        M = {n: {y: {"pred7": [0.0, 0], "ros": [0.0, 0], "rho": [], "rho_c": [], "d": [], "d_c": []}
                 for y in years} for n in names}
        self.date_rows, self.long_rows = [], []
        for y in years:
            gl = games[y]
            for i, d in enumerate(dates[y]):
                b, p = base[(y, d)], pos[(y, d)]
                g7 = [(w, l) for gd, w, l in gl if d < gd <= d + timedelta(days=7)]
                gr = [(w, l) for gd, w, l in gl if gd > d]
                r7, rr = prediction(g7, b["listed"], p), prediction(gr, b["listed"], p)
                seeds = self.seeds[y]
                for n in names:
                    m = M[n][y]
                    m["pred7"][0] += r7[n][0]; m["pred7"][1] += r7[n][1]
                    m["ros"][0] += rr[n][0]; m["ros"][1] += rr[n][1]
                    m["rho"].append(final_verdict(p[n], seeds, censor_at=b["n_listed"] if n == AP else None))
                    m["rho_c"].append(final_verdict(p[n], seeds, censor_at=b["n_listed"]))
                    self.long_rows.append({"candidate": n, "season": y, "as_of": d, "rho": round(m["rho"][-1], 4),
                                           "pred7_points": r7[n][0], "n7": r7[n][1]})
                if i and (d - dates[y][i - 1]).days == 7:
                    pb, pp = base[(y, dates[y][i - 1])], pos[(y, dates[y][i - 1])]
                    for n in names:
                        M[n][y]["d_c"] += week_deltas(pp[n], p[n], TOP, censor_at=pb["n_listed"])
                        if n != AP:
                            M[n][y]["d"] += week_deltas(pp[n], p[n], TOP)
                self.date_rows.append({"season": y, "as_of": d, "n_listed": b["n_listed"], "games7": r7[AP][1],
                                       "games_ros": rr[AP][1]})
        return M

    @property
    def seeds(self):
        if not hasattr(self, "_seeds"):
            s = defaultdict(dict)
            for r in csv.DictReader(open(COMMITTEE_DIR / "seed_lists.csv")):
                if int(r["overall_seed"]) <= TOP_N:
                    s[int(r["season"])][int(r["team_id"])] = int(r["overall_seed"])
            self._seeds = s
        return self._seeds

    @staticmethod
    def agg(M, n, ys):
        p7 = [sum(M[n][y]["pred7"][0] for y in ys), sum(M[n][y]["pred7"][1] for y in ys)]
        pr = [sum(M[n][y]["ros"][0] for y in ys), sum(M[n][y]["ros"][1] for y in ys)]
        d_c = [x for y in ys for x in M[n][y]["d_c"]]
        d = [x for y in ys for x in M[n][y]["d"]]
        return {"pred7": p7[0] / p7[1] if p7[1] else None, "n7": p7[1],
                "ros": pr[0] / pr[1] if pr[1] else None, "n_ros": pr[1],
                "rho": mean(mean(M[n][y]["rho"]) for y in ys), "rho_c": mean(mean(M[n][y]["rho_c"]) for y in ys),
                "stab_c": med(d_c), "stab_c_mean": mean(d_c) if d_c else None,
                "stab": med(d), "stab_mean": mean(d) if d else None}

    # ------------------------------------------------------------------ selection
    OBJECTIVES = ("borda", "pred7", "rho")

    def _choose(self, M, cands, ys, objective):
        a = {n: self.agg(M, n, ys) for n in cands}

        def ranks(key, rev):
            vals = sorted({a[n][key] for n in cands}, reverse=rev)
            # average rank over ties
            out = {}
            for v in vals:
                tied = [n for n in cands if a[n][key] == v]
                start = 1 + sum(1 for n in cands if (a[n][key] > v if rev else a[n][key] < v))
                for n in tied:
                    out[n] = start + (len(tied) - 1) / 2
            return out

        if objective == "pred7":
            key = {n: (-a[n]["pred7"], -a[n]["rho"]) for n in cands}
        elif objective == "rho":
            key = {n: (-a[n]["rho"], -a[n]["pred7"]) for n in cands}
        else:
            r1, r2 = ranks("pred7", True), ranks("rho", True)
            key = {n: (r1[n] + r2[n], -a[n]["pred7"]) for n in cands}
        return min(cands, key=lambda n: (key[n], not n.startswith("w="), n))

    def _select(self, years, M, names):
        cands = [c[0] for c in CANDIDATES]
        statics = [c for c in cands if c.startswith("w=")]
        sel = {}
        for obj in self.OBJECTIVES:
            for label, pool in (("all", cands), ("static", statics)):
                folds = {y: self._choose(M, pool, [x for x in years if x != y] or years, obj) for y in years}
                sel[(obj, label)] = {"folds": folds, "full": self._choose(M, pool, years, obj)}
        return sel

    # ------------------------------------------------------------------ head-to-head
    def _h2h(self, years, dates, base, games, sel, opt):
        """For the Borda pick on the full sample (static and all): prediction with H2H moves at each tau."""
        taus = [float(x) for x in opt["taus"].split(",") if x]
        res = {}
        for label in ("static", "all"):
            name = sel[("borda", label)]["full"]
            _, a, e = next(c for c in CANDIDATES if c[0] == name)
            per = {t: {y: {"p7": [0.0, 0], "ros": [0.0, 0], "base7": [0.0, 0], "base_ros": [0.0, 0],
                           "moves": 0, "chg7": [0, 0], "chg_ros": [0, 0]} for y in years} for t in taus}
            for y in years:
                ds = dates[y]
                for d in ds:
                    b = base[(y, d)]
                    frac = (d - ds[0]).days / max(1, (ds[-1] - ds[0]).days)
                    w = ramp_weight(frac, a, e)
                    score = {t: w * b["zr"][t] + (1 - w) * b["zp"][t] for t in b["zr"]}
                    order = sorted(score, key=lambda t: (-score[t], t))
                    base_pos = {t: i for i, t in enumerate(order, start=1)}
                    sd = float(np.std([score[t] for t in b["pool"]]))
                    g7 = [(wn, ls) for gd, wn, ls in games[y] if d < gd <= d + timedelta(days=7)]
                    gr = [(wn, ls) for gd, wn, ls in games[y] if gd > d]
                    for tau in taus:
                        new, moved = head_to_head(order, score, b["wins"], tau * sd, eligible=b["pool"])
                        hp = {t: i for i, t in enumerate(new, start=1)}
                        rec = per[tau][y]
                        rec["moves"] += len(moved)
                        for key, gl, chg, bkey in (("p7", g7, "chg7", "base7"), ("ros", gr, "chg_ros", "base_ros")):
                            r = prediction(gl, b["listed"], {"h": hp, "b": base_pos})
                            rec[key][0] += r["h"][0]; rec[key][1] += r["h"][1]
                            rec[bkey][0] += r["b"][0]; rec[bkey][1] += r["b"][1]
                            for wn, ls in gl:
                                if wn in b["listed"] and ls in b["listed"] and \
                                        (hp[wn] < hp[ls]) != (base_pos[wn] < base_pos[ls]):
                                    rec[chg][0] += 1
                                    rec[chg][1] += hp[wn] < hp[ls]
            res[label] = (name, per)
        return res

    # ------------------------------------------------------------------ report
    def _write(self, out, stamp, years, dates, base, M, sel, h2h, names):
        cands = [c[0] for c in CANDIDATES]
        f = lambda x, nd=3: "—" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))
        pct = lambda x: "—" if x is None else f"{100 * x:.1f}%"

        def beats(n, y, key):
            m, ap = M[n][y], M[AP][y]
            if key in ("pred7", "ros"):
                a = m[key][0] / m[key][1] if m[key][1] else None
                b = ap[key][0] / ap[key][1] if ap[key][1] else None
                return None if a is None else (a > b) - (a < b)
            if key == "rho":
                a, b = mean(m["rho"]), mean(ap["rho"])
                return (a > b) - (a < b)
            a, b = med(m["d_c"]), med(ap["d_c"])     # stability: lower is better
            return None if a is None or b is None else (a < b) - (a > b)

        def wtl(n, ys, key):
            r = [beats(n, y, key) for y in ys]
            return f"{r.count(1)}-{r.count(0)}-{r.count(-1)}"

        # grid CSV
        with open(out / "grid.csv", "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["candidate", "pred7", "n7", "pred_ros", "n_ros", "rho_top40", "rho_top40_censored",
                        "stab_median_censored", "stab_mean_censored", "stab_median", "stab_mean",
                        "seasons_wtl_pred7", "seasons_wtl_ros", "seasons_wtl_rho", "seasons_wtl_stab"])
            for n in names:
                a = self.agg(M, n, years)
                w.writerow([n, f(a["pred7"], 4), a["n7"], f(a["ros"], 4), a["n_ros"], f(a["rho"], 4), f(a["rho_c"], 4),
                            a["stab_c"], f(a["stab_c_mean"], 3), a["stab"], f(a["stab_mean"], 3),
                            *(("",) * 4 if n == AP else [wtl(n, years, k) for k in ("pred7", "ros", "rho", "stab")])])
        with open(out / "per_season.csv", "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["candidate", "season", "pred7", "n7", "pred_ros", "n_ros", "rho", "rho_censored",
                        "stab_median_censored", "stab_median"])
            for n in names:
                for y in years:
                    a = self.agg(M, n, [y])
                    w.writerow([n, y, f(a["pred7"], 4), a["n7"], f(a["ros"], 4), a["n_ros"], f(a["rho"], 4),
                                f(a["rho_c"], 4), a["stab_c"], a["stab"]])
        with open(out / "dates.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(self.date_rows[0]), lineterminator="\n")
            w.writeheader(); w.writerows(self.date_rows)
        with open(out / "per_date.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(self.long_rows[0]), lineterminator="\n")
            w.writeheader(); w.writerows(self.long_rows)

        apa = self.agg(M, AP, years)
        L = ["# Power 30 v2, step 1: résumé + AdjEM blend against the AP poll", ""]
        L += [f"- {k}: `{v}`" for k, v in stamp.items()]
        L += [f"- seasons: {years} ({len(years)}); poll dates: {sum(len(dates[y]) for y in years)} "
              "(every AP poll whose as-of Sunday is Dec 12 … Selection Sunday; as-of = the Sunday before the poll's Monday)",
              f"- AP-listed teams per poll (Top 25 + others receiving votes): median "
              f"{med([b['n_listed'] for b in base.values()])}, min {min(b['n_listed'] for b in base.values())}", ""]

        def row(n, a):
            return (f"| {n} | {pct(a['pred7'])} | {pct(a['ros'])} | {f(a['rho'])} | {f(a['rho_c'])} | "
                    f"{f(a['stab_c'], 1)} ({f(a['stab_c_mean'], 2)}) | "
                    + ("— | — | — | — |" if n == AP else
                       f"{wtl(n, years, 'pred7')} | {wtl(n, years, 'ros')} | {wtl(n, years, 'rho')} | {wtl(n, years, 'stab')} |"))

        hdr = ["| candidate | 7-day pred | rest-of-season pred | top-40 ρ | top-40 ρ (censored) | stability median (mean) | "
               "seasons W-T-L vs AP: 7-day | ROS | ρ | stability |", "|---|---|---|---|---|---|---|---|---|---|"]

        # selection
        L += ["## Selection (leave one season out)", "",
              "Objectives over the training seasons: **borda** = sum of the candidate's rank on pooled 7-day "
              "prediction and its rank on mean top-40 ρ (primary); **pred7** = pooled 7-day prediction alone; "
              "**rho** = mean top-40 ρ alone. Pools: static w only, or static + time-varying.", "",
              "| objective | pool | full-sample pick | fold picks |", "|---|---|---|---|"]
        for (obj, label), s in sel.items():
            picks = defaultdict(list)
            for y, c in s["folds"].items():
                picks[c].append(y)
            L.append(f"| {obj} | {label} | {s['full']} | " + "; ".join(f"{c} ×{len(v)}" for c, v in picks.items()) + " |")
        L.append("")

        for obj, label in (("borda", "static"), ("borda", "all"), ("pred7", "static"), ("rho", "static")):
            s = sel[(obj, label)]
            L += [f"### Held-out: {obj}, {label} pool", "",
                  "Each season scored with the setting chosen without it.", "",
                  "| season | held-out pick | 7-day pred (AP) | ROS pred (AP) | top-40 ρ (AP) | stability median (AP) |",
                  "|---|---|---|---|---|---|"]
            wins = defaultdict(list)
            tot = {"p7": [0.0, 0], "ros": [0.0, 0]}
            rhos, stabs = [], []
            for y in years:
                c = s["folds"][y]
                a, b = self.agg(M, c, [y]), self.agg(M, AP, [y])
                L.append(f"| {y} | {c} | {pct(a['pred7'])} ({pct(b['pred7'])}), n {a['n7']} | "
                         f"{pct(a['ros'])} ({pct(b['ros'])}) | {f(a['rho'])} ({f(b['rho'])}) | "
                         f"{f(a['stab_c'], 1)} ({f(b['stab_c'], 1)}) |")
                for k in ("pred7", "ros", "rho", "stab"):
                    wins[k].append(beats(c, y, k))
                tot["p7"][0] += M[c][y]["pred7"][0]; tot["p7"][1] += M[c][y]["pred7"][1]
                tot["ros"][0] += M[c][y]["ros"][0]; tot["ros"][1] += M[c][y]["ros"][1]
                rhos.append(mean(M[c][y]["rho"])); stabs += M[c][y]["d_c"]
            L += ["", f"Held-out pooled: 7-day {pct(tot['p7'][0] / tot['p7'][1])} vs AP {pct(apa['pred7'])}; "
                  f"ROS {pct(tot['ros'][0] / tot['ros'][1])} vs AP {pct(apa['ros'])}; "
                  f"ρ {f(mean(rhos))} vs AP {f(apa['rho'])}; stability median {f(med(stabs), 1)} "
                  f"(mean {f(mean(stabs), 2)}) vs AP {f(apa['stab_c'], 1)} ({f(apa['stab_c_mean'], 2)}).", "",
                  "Seasons beating AP (win-tie-loss): " + "; ".join(
                      f"{k} {v.count(1)}-{v.count(0)}-{v.count(-1)}" for k, v in wins.items()), ""]

        L += ["## Full grid: static w (pooled over all seasons, in-sample)", ""] + hdr
        L += [row(n, self.agg(M, n, years)) for n in [c for c in cands if c.startswith("w=")]] + [row(AP, apa), ""]
        L += ["## Time-varying w: the 10 best by Borda (full list in grid.csv)", ""] + hdr
        ramps = [c for c in cands if c.startswith("ramp")]
        aa = {n: self.agg(M, n, years) for n in ramps}
        r1 = {n: sorted(ramps, key=lambda m: -aa[m]["pred7"]).index(n) for n in ramps}
        r2 = {n: sorted(ramps, key=lambda m: -aa[m]["rho"]).index(n) for n in ramps}
        L += [row(n, aa[n]) for n in sorted(ramps, key=lambda n: (r1[n] + r2[n], n))[:10]] + [row(AP, apa), ""]

        L += ["## Head-to-head (neighbouring teams' season series)", "",
              "At the full-sample Borda pick: a team that won the season series moves directly ahead of the team just "
              "above it when the score gap is at most τ × the pool SD of the score (v1 engine, pool teams only). "
              "Changed picks = games between AP-listed teams whose higher-ranked side H2H flips.", "",
              "| pick | τ | moves | 7-day pred: base → H2H | changed 7-day picks (H2H right) | ROS: base → H2H | "
              "changed ROS picks (H2H right) | seasons H2H better / same / worse (7-day) |", "|---|---|---|---|---|---|---|---|"]
        for label, (name, per) in h2h.items():
            for tau, ys in per.items():
                s = lambda k: sum(ys[y][k][0] for y in years) / sum(ys[y][k][1] for y in years)
                c7 = [sum(ys[y]["chg7"][i] for y in years) for i in (0, 1)]
                cr = [sum(ys[y]["chg_ros"][i] for y in years) for i in (0, 1)]
                per_season = [(ys[y]["p7"][0] > ys[y]["base7"][0]) - (ys[y]["p7"][0] < ys[y]["base7"][0]) for y in years]
                L.append(f"| {name} | {tau:g} | {sum(ys[y]['moves'] for y in years)} | {pct(s('base7'))} → {pct(s('p7'))} | "
                         f"{c7[0]} ({c7[1]}) | {pct(s('base_ros'))} → {pct(s('ros'))} | {cr[0]} ({cr[1]}) | "
                         f"{per_season.count(1)} / {per_season.count(0)} / {per_season.count(-1)} |")
        L += ["", "## Definitions", "",
              "- **7-day prediction**: games dated Monday–Sunday after the poll's as-of Sunday, between two teams the AP "
              "lists (Top 25 or receiving votes) at that poll; share won by the team the ranking puts higher. AP ties "
              "(others with equal points) score 0.5. Every candidate is scored on exactly AP's games.",
              "- **Rest-of-season**: the same, for every later game of the season (conference and NCAA tournaments "
              "included); a game counts once per earlier poll date.",
              "- **Top-40 ρ**: Spearman(committee overall seed, ranking position) over the committee's top 40 at that "
              "date, averaged over the season's poll dates. AP's unlisted teams tie just below its last listed team; "
              "'censored' applies the same cut to the model.",
              "- **Stability**: |Δposition| from the previous week (7 days earlier; gaps skipped) for each team in the "
              "current top 30; previous positions beyond the AP list's length are censored at length + 1 for both "
              "the model and AP. Lower is better; the season's median is compared.",
              "- Blend: S = w z(résumé pillar .35 SOR/.30 WAB/.35 GV) + (1 − w) z(power pillar = mean z(AdjEM with "
              "prior), z(AdjEM without)), z on the v1 pool (top 100 AdjEM ∪ top 100 WAB). Ramp: w rises linearly "
              "from w_start on the season's first poll date to w_end on Selection Sunday.", ""]
        (out / "report.md").write_text("\n".join(L) + "\n")
