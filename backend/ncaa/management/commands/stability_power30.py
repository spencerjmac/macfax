"""
Management command: stability_power30
Power 30 week-to-week stability report (Task 8) and the early-season ramp (experiment 6). No DB writes.

Weekly as-of runs every Monday from the first Monday of December to Selection Sunday for each season, using
backtest_power30's input cache (same key: data fingerprint, margin cap, benchmark ranks, code hash).
Configs: (A) résumé only all season; one ramp config per --w0, where the power weight is
w0 * max(0, 1 - (date - Dec 1) / (reveal date - Dec 1)). Metrics: ncaa.analytics.power30_stability.

Usage:
    python manage.py stability_power30 --out-dir ~/macfax-runs/power30-stability
"""

import csv
import hashlib
import os
import time
from collections import defaultdict
from datetime import date
from statistics import mean, median
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from ncaa.analytics.power30 import build_power30
from ncaa.analytics.power30_backtest import reveal_metrics
from ncaa.analytics.power30_stability import (PERIODS, most_volatile, period, ramp_power_weight, stability,
                                             weekly_dates)
from ncaa.management.commands.backtest_power30 import (COMMITTEE_DIR, CUTOFF_FILE, Command as Backtest, _floats,
                                                       code_hash, commit_sha, global_fingerprint,
                                                       load_reveal_cutoffs, reveal_as_of, season_fingerprint)
from ncaa.models import Game, Season, Team


class Command(BaseCommand):
    help = "Power 30 weekly stability and early-season ramp report (no DB writes)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--seasons", default="2022,2023,2024,2025,2026")
        parser.add_argument("--w0", default="0.3,0.5", help="Ramp starting power weights (one config each)")
        parser.add_argument("--top", type=int, default=30)
        parser.add_argument("--cache-dir", default=os.path.expanduser("~/.cache/macfax/power30"))
        parser.add_argument("--refresh", action="store_true")
        parser.add_argument("--reveal-file", default=str(COMMITTEE_DIR / "top16_reveals.csv"))
        parser.add_argument("--reveal-cutoff-file", default=str(CUTOFF_FILE),
                            help="Per-reveal data cutoffs (seasons not listed use reveal date - 1)")
        parser.add_argument("--margin-cap", type=float, default=1000.0, help="Game value cap C (1000 = uncapped)")
        parser.add_argument("--sor-rank", type=int, default=25)
        parser.add_argument("--bubble-rank", type=int, default=None)
        parser.add_argument("--gv-rank", type=int, default=5)
        parser.add_argument("--pool-size", type=int, default=100)
        parser.add_argument("--tau", type=float, default=0.0)
        parser.add_argument("--sor-weight", type=float, default=0.35)
        parser.add_argument("--wab-weight", type=float, default=0.30)
        parser.add_argument("--gv-weight", type=float, default=0.35)

    def handle(self, *args, **opt):
        t0 = time.time()
        out_dir = Path(os.path.expanduser(opt["out_dir"]))
        out_dir.mkdir(parents=True, exist_ok=True)
        opt["cache_dir"] = os.path.expanduser(opt["cache_dir"])
        years = _floats(opt["seasons"], int)
        w0s = _floats(opt["w0"])
        configs = [("A résumé only", 0.0)] + [(f"ramp w0={w:g}", w) for w in w0s]
        reveal_rows = defaultdict(list)
        for r in csv.DictReader(open(opt["reveal_file"])):
            reveal_rows[int(r["season"])].append(r)

        bt = Backtest(stdout=self.stdout, stderr=self.stderr)
        bt.code, bt.hits, bt.misses = code_hash(), 0, 0
        seasons = {s.year: s for s in Season.objects.filter(year__in=years)}
        missing = [y for y in years if y not in seasons or not seasons[y].selection_sunday_date or y not in reveal_rows]
        if missing:
            raise CommandError(f"Seasons without a Selection Sunday or reveal: {missing}")
        glob = global_fingerprint()
        fps = {y: hashlib.sha256((season_fingerprint(seasons[y]) + glob).encode()).hexdigest() for y in years}
        data_fp = hashlib.sha256("".join(fps[y] for y in years).encode()).hexdigest()[:16]

        def order(inp, w):
            rows, _ = build_power30(inp["teams"], inp["wins"], pool_size=opt["pool_size"], w_resume=w,
                                    tau=opt["tau"], w_sor=opt["sor_weight"], w_wab=opt["wab_weight"],
                                    w_gv=opt["gv_weight"])
            return [r["team_id"] for r in rows]

        cutoffs = load_reveal_cutoffs(opt["reveal_cutoff_file"])
        series = {c: {} for c, _ in configs}     # config -> season -> [(date, order)]
        weights = {c: {} for c, _ in configs}    # config -> (season, date) -> power weight
        reveal = {c: {} for c, _ in configs}
        failures = []
        for y in years:
            s = seasons[y]
            dec1, rdate = date(y - 1, 12, 1), date.fromisoformat(reveal_rows[y][0]["reveal_date"])
            for c, _ in configs:
                series[c][y] = []
            for d in weekly_dates(y, s.selection_sunday_date):
                inp = bt._inputs(s, d, fps[y], opt)
                for c, w0 in configs:
                    pw = ramp_power_weight(d, dec1, rdate, w0)
                    try:
                        series[c][y].append((d, order(inp, 1.0 - pw)))
                        weights[c][(y, d)] = pw
                    except ValueError as e:
                        failures.append((c, y, d, str(e)))
            asof = reveal_as_of(y, rdate, cutoffs)                      # games known when the reveal was made
            inp = bt._inputs(s, asof, fps[y], opt)
            for c, w0 in configs:
                pw = ramp_power_weight(asof, dec1, rdate, w0)
                reveal[c][y] = (pw, reveal_metrics(order(inp, 1.0 - pw), reveal_rows[y]))

        stats = {c: {y: stability(series[c][y], top=opt["top"]) for y in years} for c, _ in configs}
        names = dict(Team.objects.values_list("id", "name"))
        end_fp = hashlib.sha256("".join(
            hashlib.sha256((season_fingerprint(seasons[y]) + global_fingerprint()).encode()).hexdigest()
            for y in years).encode()).hexdigest()[:16]
        stamp = {"commit": commit_sha(), "data_fingerprint": data_fp, "code_hash": bt.code[:16],
                 "config": f"τ {opt['tau']:g}, P {opt['pool_size']}, C {opt['margin_cap']:g}, weights SOR/WAB/GV "
                           f"{opt['sor_weight']:g}/{opt['wab_weight']:g}/{opt['gv_weight']:g}",
                 "cache": f"{bt.hits} hits, {bt.misses} solved ({opt['cache_dir']})",
                 "runtime_s": round(time.time() - t0, 1)}
        self._write(out_dir, stamp, configs, years, series, weights, stats, reveal, failures, names, opt)
        if end_fp != data_fp:
            warn = (f"WARNING: the data changed during this run (fingerprint {data_fp} at start, {end_fp} at end). "
                    "Rerun.")
            with open(out_dir / "stability.md", "a") as fh:
                fh.write("\n" + warn + "\n")
            self.stderr.write(warn)
        self.stdout.write(f"commit {stamp['commit']}  data {data_fp}  cache {stamp['cache']}  -> {out_dir}")

    # ------------------------------------------------------------------ output
    @staticmethod
    def _games(team_id, d0, d1, names):
        qs = (Game.objects.filter(Q(home_team_id=team_id) | Q(away_team_id=team_id), status="final",
                                  game_date__gt=d0, game_date__lte=d1, home_score__isnull=False)
              .order_by("game_date", "id"))
        out = []
        for g in qs:
            home = g.home_team_id == team_id
            opp = g.away_team_id if home else g.home_team_id
            us, them = (g.home_score, g.away_score) if home else (g.away_score, g.home_score)
            site = "N" if g.neutral_site else ("H" if home else "A")
            out.append(f"{g.game_date:%m-%d} {'W' if us > them else 'L'} {us}-{them} "
                       f"{'vs' if site != 'A' else '@'} {names.get(opp, opp)} ({site})")
        return out

    def _write(self, out_dir, stamp, configs, years, series, weights, stats, reveal, failures, names, opt):
        top = opt["top"]
        with open(out_dir / "weekly_top30.csv", "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["config", "season", "date", "power_weight", "rank", "team_id", "team"])
            for c, _ in configs:
                for y in years:
                    for d, o in series[c][y]:
                        for i, t in enumerate(o[:top], start=1):
                            w.writerow([c, y, d, round(weights[c][(y, d)], 4), i, t, names.get(t, t)])
        with open(out_dir / "team_week_moves.csv", "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["config", "season", "prev_date", "date", "team_id", "team", "from", "to", "abs_delta"])
            for c, _ in configs:
                for y in years:
                    for m in stats[c][y]["moves"]:
                        w.writerow([c, y, m["prev_date"], m["date"], m["team"], names.get(m["team"]), m["from"],
                                    m["to"], m["delta"]])

        def pooled(c, k):
            deltas, turn, weeks, largest = [], [], 0, None
            for y in years:
                srs = series[c][y]
                for (d0, o0), (d1, o1) in zip(srs, srs[1:]):
                    if period(d1) != k:
                        continue
                    p = {t: i for i, t in enumerate(o0, start=1)}
                    cr = {t: i for i, t in enumerate(o1, start=1)}
                    deltas += [abs(cr[t] - p[t]) for t in o1[:top] if t in p]
                    turn.append(len(set(o1[:top]) - set(o0[:top])))
                    weeks += 1
                lg = stats[c][y]["periods"][k]["largest_top10"]
                if lg and (largest is None or lg["delta"] > largest[1]["delta"]):
                    largest = (y, lg)
            return {"weeks": weeks, "median": median(deltas) if deltas else None, "mean": mean(deltas) if deltas else None,
                    "turn_mean": mean(turn) if turn else None, "turn_max": max(turn) if turn else None,
                    "largest": largest}

        def mv(lg):
            if not lg:
                return "—"
            y, m = lg
            return f"{names.get(m['team'])} {m['date']} {m['from']}→{m['to']}"

        L = ["# Power 30 stability and early-season ramp (Task 8)", ""] + [f"- {k}: `{v}`" for k, v in stamp.items()]
        L += [f"- seasons {years}; weekly as-of dates: every Monday from the first Monday of December, then Selection "
              "Sunday (games on or before the date count).",
              "- configs: " + "; ".join(f"**{c}**" + (" (power weight 0)" if w0 == 0 else
                                                      f" (power weight {w0:g} × max(0, 1 − (date − Dec 1)/(reveal − Dec 1)))")
                                         for c, w0 in configs),
              f"- a week belongs to the period of its later date; |Δrank| is over teams in that week's top {top} "
              f"(rank change from the previous Monday); turnover = teams entering the top {top} (= teams leaving); "
              "largest top-10 move = biggest |Δrank| for a team in the top 10 of either week.", ""]
        if failures:
            L += ["**Dates the build refused (skipped):**", ""] + [f"- {c} {y} {d}: {e}" for c, y, d, e in failures] + [""]

        L += [f"## Pooled over {len(years)} seasons", "",
              "| config | period | weeks | median abs Δrank (top 30) | mean abs Δrank | turnover per week (mean / max) | "
              "largest top-10 move |", "|---|---|---|---|---|---|---|"]
        for c, _ in configs:
            for k in PERIODS:
                p = pooled(c, k)
                if not p["weeks"]:
                    L.append(f"| {c} | {k} | 0 | — | — | — | — |")
                    continue
                L.append(f"| {c} | {k} | {p['weeks']} | {p['median']:g} | {p['mean']:.2f} | "
                         f"{p['turn_mean']:.2f} / {p['turn_max']} | {mv(p['largest'])} |")
        L += ["", "## Per season (median abs Δrank / mean turnover per week)", "",
              "| season | config | " + " | ".join(PERIODS) + " |", "|---|---|" + "---|" * len(PERIODS)]
        for y in years:
            for c, _ in configs:
                cells = []
                for k in PERIODS:
                    s = stats[c][y]["periods"][k]
                    cells.append("—" if not s["weeks"] else f"{s['median_delta']:g} / {s['turnover_mean']:.1f}")
                L.append(f"| {y} | {c} | " + " | ".join(cells) + " |")
        L += ["", "## Largest top-10 move per season and period", "", "| season | config | " + " | ".join(PERIODS) + " |",
              "|---|---|" + "---|" * len(PERIODS)]
        for y in years:
            for c, _ in configs:
                cells = []
                for k in PERIODS:
                    m = stats[c][y]["periods"][k]["largest_top10"]
                    cells.append("—" if not m else f"{names.get(m['team'])} {m['date']:%m-%d} {m['from']}→{m['to']}")
                L.append(f"| {y} | {c} | " + " | ".join(cells) + " |")

        L += ["", "## February reveals", "", "Scored as of each reveal's data cutoff (reveal_cutoffs.csv). The ramp's "
              "power weight reaches 0 on the reveal date, so at the cutoff it is still slightly above 0.", "",
              "| season | reveal date | " + " | ".join(f"{c}: power weight / overlap / line MAE" for c, _ in configs) + " |",
              "|---|---|" + "---|" * len(configs)]
        for y in years:
            cells = [f"{reveal[c][y][0]:g} / {reveal[c][y][1]['overlap']}/{reveal[c][y][1]['n']} / "
                     f"{reveal[c][y][1]['line_mae']:.3f}" for c, _ in configs]
            L.append(f"| {y} | {reveal_rows_date(y, opt)} | " + " | ".join(cells) + " |")
        same = all(reveal[c][y][1] == reveal[configs[0][0]][y][1] for c, _ in configs for y in years)
        L += ["", f"Reveal metrics identical across configs: **{same}**.", ""]

        L += ["## Five most volatile team-weeks per config", "",
              f"Team-weeks of teams in the top {top} of either week, biggest abs Δrank first; games are those after the "
              "previous Monday through the current date.", ""]
        for c, _ in configs:
            allm = [dict(m, season=y) for y in years for m in stats[c][y]["moves"]]
            L += [f"### {c}", "", "| team | season | week | rank | games that week |", "|---|---|---|---|---|"]
            for m in most_volatile(allm, 5):
                games = self._games(m["team"], m["prev_date"], m["date"], names)
                L.append(f"| {names.get(m['team'])} | {m['season']} | {m['prev_date']:%m-%d} → {m['date']:%m-%d} | "
                         f"{m['from']} → {m['to']} | {'; '.join(games) or 'no games'} |")
            L.append("")
        (out_dir / "stability.md").write_text("\n".join(L) + "\n")


def reveal_rows_date(y, opt):
    for r in csv.DictReader(open(opt["reveal_file"])):
        if int(r["season"]) == y:
            return r["reveal_date"]
    return ""
