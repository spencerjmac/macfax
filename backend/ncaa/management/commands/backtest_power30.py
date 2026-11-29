"""
Management command: backtest_power30
Power 30 against the committee: every Selection Sunday (seed lists) and February top-16 reveal in
ncaa/data/committee. Writes nothing to the DB; a report and CSVs go to --out-dir.

Per date, the expensive inputs (as-of ratings with and without the BPR prior, and the résumé inputs) are
cached as JSON under --cache-dir, keyed by a fingerprint of the DB rows the solver reads, the résumé
parameters (margin cap C, benchmark ranks) and a hash of the code that builds them. The composite (w, tau,
pool size, résumé weights) is rebuilt in memory, so --sweep-* grids cost no solves.

At-large selection skips teams in ncaa/data/committee/ineligible.csv (postseason bans, reclassifying
teams); ordering metrics keep them.

Configs: AdjEM alone (with prior), résumé pillar alone, WAB alone, NET alone (Selection Sundays 2019-26
only, from ncaa/data/committee/net_selection_sunday.csv: a baseline, never a production input), the
default composite, plus any sweep grid. Metrics: ncaa.analytics.power30_backtest.

Usage:
    python manage.py backtest_power30 --out-dir ~/macfax-runs/power30-backtest
"""

import csv
import hashlib
import itertools
import json
import os
import subprocess
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from ncaa.analytics.power30 import build_power30
from ncaa.analytics.power30_backtest import (aggregate_reveals, aggregate_selection, head_to_head_counts,
                                             reveal_metrics, selection_sunday_metrics)
from ncaa.analytics.power30_loso import choose, fold_objective, loso, objective
from ncaa.analytics.resume import default_bubble_rank
from ncaa.management.commands.compute_power30 import power30_inputs
from ncaa.models import Season, Team

CACHE_VERSION = 1
COMMITTEE_DIR = Path(settings.BASE_DIR) / "ncaa" / "data" / "committee"
# Files whose code turns DB rows into the cached inputs; their contents are part of the cache key.
CODE_FILES = ["ncaa/management/commands/compute_adjusted_ratings.py", "ncaa/management/commands/compute_resume.py",
              "ncaa/management/commands/compute_power30.py", "ncaa/analytics/resume.py",
              "api/matchup_engine.py", "ncaa/utils/d1.py", "ncaa/models/games.py"]

NET = "NET"
BASELINES = ["AdjEM (prior)", "Résumé pillar", "WAB", NET]
DEFAULT = "Default composite"
CONFIGS = BASELINES + [DEFAULT]


GROUP_NAMES = ["all", "all ex 2021", "2012-18", "2019-26", "2019-26 ex 2021"]


def groups(years) -> dict:
    """Season groups in GROUP_NAMES order; empty groups dropped."""
    ys = sorted(years)
    g = {"all": ys, "all ex 2021": [y for y in ys if y != 2021],
         "2012-18": [y for y in ys if y <= 2018], "2019-26": [y for y in ys if y >= 2019],
         "2019-26 ex 2021": [y for y in ys if y >= 2019 and y != 2021]}
    return {k: v for k, v in g.items() if v}


def _md5(sql: str, params=()) -> str:
    with connection.cursor() as cur:
        cur.execute(f"SELECT md5(coalesce(string_agg(t::text, '|' ORDER BY t.id), '')) FROM ({sql}) t", params)
        return cur.fetchone()[0]


def season_fingerprint(season: Season) -> str:
    """md5s of every row the as-of solver and résumé read for this season."""
    y, sid = season.year, season.id
    parts = [
        _md5("SELECT * FROM core_season WHERE id = %s", [sid]),
        _md5("SELECT * FROM core_game WHERE season_year = %s", [y]),
        _md5("SELECT * FROM core_teamgamestats WHERE game_id IN (SELECT id FROM core_game WHERE season_year = %s)",
             [y]),
        _md5("SELECT * FROM core_nationalaverages WHERE season_id = %s", [sid]),
        _md5("SELECT * FROM core_teamseasonmetrics WHERE season_id = %s", [sid]),
        _md5("SELECT * FROM core_teamseasonmembership WHERE season_id = %s", [sid]),
        _md5("SELECT * FROM core_teamseasonprojection WHERE projected_season_year = %s", [y]),
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def global_fingerprint() -> str:
    parts = [_md5("SELECT * FROM core_pipelineconfig"), _md5("SELECT id, slug, is_d1 FROM core_team")]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def code_hash() -> str:
    h = hashlib.sha256()
    for f in CODE_FILES:
        h.update((Path(settings.BASE_DIR) / f).read_bytes())
    return h.hexdigest()


def commit_sha() -> str:
    try:
        sha = subprocess.run(["git", "-C", str(settings.BASE_DIR), "rev-parse", "HEAD"], capture_output=True,
                             text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(settings.BASE_DIR), "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True, check=True).stdout.strip()
        return sha + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _to_json(inp: dict) -> dict:
    return {"teams": {str(t): v for t, v in inp["teams"].items()},
            "wins": [[a, b, n] for (a, b), n in sorted(inp["wins"].items())],
            "use_bpr_prior": inp["use_bpr_prior"], "params": inp["params"],
            "ratings_prior": {str(t): v for t, v in inp["ratings_prior"].items()},
            "ratings_no_prior": {str(t): v for t, v in inp["ratings_no_prior"].items()}}


def _from_json(d: dict) -> dict:
    return {"teams": {int(t): v for t, v in d["teams"].items()},
            "wins": {(a, b): n for a, b, n in d["wins"]},
            "use_bpr_prior": d["use_bpr_prior"], "params": d["params"],
            "ratings_prior": {int(t): v for t, v in d["ratings_prior"].items()},
            "ratings_no_prior": {int(t): v for t, v in d["ratings_no_prior"].items()}}


def _desc(values: dict) -> list:
    return sorted(values, key=lambda t: (-values[t], t))


def _floats(s: str, cast=float) -> list:
    return [cast(x) for x in s.split(",") if x.strip()] if s else []


def _fmt(x, nd=3):
    return "" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


class Command(BaseCommand):
    help = "Backtest Power 30 against committee seed lists and February reveals (no DB writes)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True, help="Report and CSVs go here")
        parser.add_argument("--cache-dir", default=os.path.expanduser("~/.cache/macfax/power30"),
                            help="Per-date input cache (default ~/.cache/macfax/power30)")
        parser.add_argument("--refresh", action="store_true", help="Ignore the cache and re-solve every date")
        parser.add_argument("--seasons", default="", help="Comma list of seasons (default: all in the fixtures)")
        parser.add_argument("--seed-file", default=str(COMMITTEE_DIR / "seed_lists.csv"))
        parser.add_argument("--reveal-file", default=str(COMMITTEE_DIR / "top16_reveals.csv"))
        parser.add_argument("--ineligible-file", default=str(COMMITTEE_DIR / "ineligible.csv"),
                            help="Teams ineligible for the tournament, dropped from at-large picks ('' = none)")
        parser.add_argument("--net-file", default=str(COMMITTEE_DIR / "net_selection_sunday.csv"),
                            help="Selection Sunday NET (baseline config; seasons it covers only)")
        # cached-input parameters (part of the cache key)
        parser.add_argument("--margin-cap", type=float, default=15.0, help="Game value margin cap C (default 15)")
        parser.add_argument("--sor-rank", type=int, default=25)
        parser.add_argument("--bubble-rank", type=int, default=None, help="Default 61 (70 from 2027)")
        parser.add_argument("--gv-rank", type=int, default=5)
        # composite parameters (in memory)
        parser.add_argument("--resume-weight", type=float, default=0.60)
        parser.add_argument("--tau", type=float, default=0.30)
        parser.add_argument("--pool-size", type=int, default=100)
        parser.add_argument("--sor-weight", type=float, default=0.35)
        parser.add_argument("--wab-weight", type=float, default=0.30)
        parser.add_argument("--gv-weight", type=float, default=0.35)
        parser.add_argument("--qs-weight", type=float, default=0.0,
                            help="Résumé weight on the quadrant score Q1W + .5 Q2W - Q3L - 2 Q4L (default 0)")
        parser.add_argument("--resume-variants", default="",
                            help="Extra configs 'name=SOR/WAB/GV/QS;...' at the default w, tau and P")
        parser.add_argument("--sweep-w", default="", help="Comma list of résumé weights w to sweep")
        parser.add_argument("--sweep-tau", default="", help="Comma list of tau values to sweep")
        parser.add_argument("--sweep-pool", default="", help="Comma list of pool sizes P to sweep")
        # leave-one-season-out selection over the composite grid (report only)
        parser.add_argument("--loso", action="store_true",
                            help="Leave-one-season-out choice among the composite grid (writes loso.md)")
        parser.add_argument("--loso-folds", default="2019,2021,2022,2023,2024,2025,2026",
                            help="Fold seasons: each = its Selection Sunday + its February reveal")
        parser.add_argument("--loso-train-reveals", default="2020",
                            help="Reveal-only seasons always in training (default 2020)")
        parser.add_argument("--loso-tie-ref", type=float, default=0.60,
                            help="Objective ties go to the w nearest this, then the lower w")
        parser.add_argument("--compare", action="store_true",
                            help="Fixed-config comparison on the --loso-folds seasons (writes compare.md)")
        parser.add_argument("--pass-margin", type=float, default=0.05,
                            help="A variant must beat the default by this much objective (default 0.05)")

    # ------------------------------------------------------------------ inputs
    def _inputs(self, season: Season, as_of: date, fp: str, opt: dict) -> dict:
        bubble = opt["bubble_rank"] if opt["bubble_rank"] is not None else default_bubble_rank(season.year)
        key_src = {"v": CACHE_VERSION, "data": fp, "code": self.code, "as_of": as_of.isoformat(),
                   "margin_cap": opt["margin_cap"], "sor_rank": opt["sor_rank"], "bubble_rank": bubble,
                   "gv_rank": opt["gv_rank"]}
        key = hashlib.sha256(json.dumps(key_src, sort_keys=True).encode()).hexdigest()
        path = Path(opt["cache_dir"]) / f"{season.year}_{as_of.isoformat()}_{key[:16]}.json"
        if path.exists() and not opt["refresh"]:
            self.hits += 1
            return _from_json(json.loads(path.read_text()))
        t0 = time.time()
        inp = power30_inputs(season.year, as_of, sor_rank=opt["sor_rank"], bubble_rank=bubble,
                             gv_rank=opt["gv_rank"], margin_cap=opt["margin_cap"])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"key": key_src, **_to_json(inp)}))
        tmp.replace(path)
        self.misses += 1
        self.stdout.write(f"  solved {season.year} {as_of} in {time.time() - t0:.1f}s")
        return _from_json(json.loads(path.read_text()))   # same round trip as a cache hit

    # ------------------------------------------------------------------ orders
    def _orders(self, inp: dict, grid: list, opt: dict) -> tuple:
        teams = inp["teams"]
        played = {t: d for t, d in teams.items() if d["games"]}
        orders = {"AdjEM (prior)": _desc({t: d["adj_em_prior"] for t, d in played.items()}),
                  "WAB": _desc({t: d["wab"] for t, d in played.items()})}
        stats = {}
        for name, w, tau, pool, weights in grid:
            rows, st = build_power30(teams, inp["wins"], pool_size=pool, w_resume=w, tau=tau, **weights)
            orders[name] = [r["team_id"] for r in rows]
            stats[name] = st
            if name == DEFAULT:
                orders["Résumé pillar"] = _desc({r["team_id"]: r["resume_score"] for r in rows})
        return orders, stats

    # ------------------------------------------------------------------ main
    def handle(self, *args, **opt):
        t_start = time.time()
        out_dir = Path(os.path.expanduser(opt["out_dir"]))
        out_dir.mkdir(parents=True, exist_ok=True)
        opt["cache_dir"] = os.path.expanduser(opt["cache_dir"])
        self.hits = self.misses = 0
        self.code = code_hash()

        seed_rows = list(csv.DictReader(open(opt["seed_file"])))
        reveal_rows = list(csv.DictReader(open(opt["reveal_file"])))
        want = set(_floats(opt["seasons"], int))
        ss_years = sorted({int(r["season"]) for r in seed_rows} & (want or {int(r["season"]) for r in seed_rows}))
        rv_years = sorted({int(r["season"]) for r in reveal_rows} & (want or {int(r["season"]) for r in reveal_rows}))
        fields = defaultdict(list)
        for r in seed_rows:
            fields[int(r["season"])].append(r)
        reveals = defaultdict(list)
        for r in reveal_rows:
            reveals[int(r["season"])].append(r)
        ineligible = defaultdict(set)
        if opt["ineligible_file"]:
            for r in csv.DictReader(open(opt["ineligible_file"])):
                ineligible[int(r["season"])].add(int(r["team_id"]))
        net = defaultdict(dict)
        if opt["net_file"] and os.path.exists(opt["net_file"]):
            for r in csv.DictReader(open(opt["net_file"])):
                if r["net_rank"]:
                    net[int(r["season"])][int(r["team_id"])] = int(r["net_rank"])

        weights = dict(w_sor=opt["sor_weight"], w_wab=opt["wab_weight"], w_gv=opt["gv_weight"],
                       w_qs=opt["qs_weight"])
        grid = [(DEFAULT, opt["resume_weight"], opt["tau"], opt["pool_size"], weights)]
        sw = _floats(opt["sweep_w"]) or [opt["resume_weight"]]
        st_ = _floats(opt["sweep_tau"]) or [opt["tau"]]
        sp = _floats(opt["sweep_pool"], int) or [opt["pool_size"]]
        for w, tau, pool in itertools.product(sw, st_, sp):
            if (w, tau, pool) != (opt["resume_weight"], opt["tau"], opt["pool_size"]):
                grid.append((f"composite w={w:g} tau={tau:g} P={pool}", w, tau, pool, weights))
        for spec in filter(None, (x.strip() for x in opt["resume_variants"].split(";"))):
            vname, _, ws = spec.partition("=")
            parts = _floats(ws.replace("/", ","))
            if not vname or len(parts) != 4:
                raise CommandError(f"--resume-variants: {spec!r} is not name=SOR/WAB/GV/QS")
            grid.append((f"variant {vname.strip()}", opt["resume_weight"], opt["tau"], opt["pool_size"],
                         dict(zip(("w_sor", "w_wab", "w_gv", "w_qs"), parts))))
        configs = CONFIGS + [g[0] for g in grid[1:]]

        seasons = {s.year: s for s in Season.objects.filter(year__in=set(ss_years) | set(rv_years))}
        missing = sorted((set(ss_years) | set(rv_years)) - seasons.keys())
        if missing:
            raise CommandError(f"Seasons not in the DB: {missing}")
        glob = global_fingerprint()
        fps = {y: hashlib.sha256((season_fingerprint(seasons[y]) + glob).encode()).hexdigest()
               for y in sorted(seasons)}
        data_fp = hashlib.sha256("".join(fps[y] for y in sorted(fps)).encode()).hexdigest()[:16]

        sel = {c: {} for c in configs}
        rev = {c: {} for c in configs}
        date_stats = []
        for y in ss_years:
            s = seasons[y]
            if not s.selection_sunday_date:
                raise CommandError(f"{y}: no selection_sunday_date")
            inp = self._inputs(s, s.selection_sunday_date, fps[y], opt)
            orders, stats = self._orders(inp, grid, opt)
            if net.get(y):
                orders[NET] = sorted(net[y], key=lambda t: (net[y][t], t))
            for c in configs:
                if c in orders:
                    sel[c][y] = selection_sunday_metrics(orders[c], fields[y], ineligible=ineligible[y])
            date_stats.append((y, "selection", s.selection_sunday_date, stats[DEFAULT]))
        for y in rv_years:
            d = date.fromisoformat(reveals[y][0]["reveal_date"])
            assert len({r["reveal_date"] for r in reveals[y]}) == 1, y
            inp = self._inputs(seasons[y], d, fps[y], opt)
            orders, stats = self._orders(inp, grid, opt)
            for c in configs:
                if c in orders:   # NET: Selection Sunday only, no February NET fixture
                    rev[c][y] = reveal_metrics(orders[c], reveals[y])
            date_stats.append((y, "reveal", d, stats[DEFAULT]))

        stamp = {"commit": commit_sha(), "data_fingerprint": data_fp, "code_hash": self.code[:16],
                 "margin_cap": opt["margin_cap"], "sor_rank": opt["sor_rank"],
                 "bubble_rank": opt["bubble_rank"] or "61 (70 from 2027)", "gv_rank": opt["gv_rank"],
                 "default": f"w={opt['resume_weight']:g} tau={opt['tau']:g} P={opt['pool_size']} "
                            f"weights SOR/WAB/GV/QS={opt['sor_weight']:g}/{opt['wab_weight']:g}/{opt['gv_weight']:g}"
                            f"/{opt['qs_weight']:g}",
                 "variants": opt["resume_variants"] or "none",
                 "ineligible": opt["ineligible_file"] or "none",
                 "cache": f"{self.hits} hits, {self.misses} solved ({opt['cache_dir']})",
                 "runtime_s": round(time.time() - t_start, 1)}
        names = dict(Team.objects.values_list("id", "name"))
        self._write(out_dir, stamp, configs, grid, sel, rev, ss_years, rv_years, date_stats, names)
        if opt["loso"]:
            self._write_loso(out_dir, stamp, grid, sel, rev, ss_years, rv_years, opt)
        if opt["compare"]:
            self._write_compare(out_dir, stamp, grid, sel, rev, ss_years, rv_years, opt)
        self.stdout.write(f"commit {stamp['commit']}  data {data_fp}  cache {stamp['cache']}  -> {out_dir}")

    # ------------------------------------------------------------------ output
    def _write(self, out_dir, stamp, configs, grid, sel, rev, ss_years, rv_years, date_stats, names):
        sg, rg = groups(ss_years), groups(rv_years)
        with open(out_dir / "selection_by_season.csv", "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["config", "season", "top40_spearman", "line_mae", "line_exact", "line_within1",
                        "all68_spearman", "hits", "k", "model_only", "committee_only"])
            for c in configs:
                for y in sorted(sel[c]):
                    m = sel[c][y]
                    w.writerow([c, y, round(m["top40_spearman"], 6), round(m["line_mae"], 6),
                                round(m["line_exact"], 6), round(m["line_within1"], 6),
                                round(m["all68_spearman"], 6), m["hits"], m["k"],
                                "; ".join(names.get(t, str(t)) for t in m["model_only"]),
                                "; ".join(names.get(t, str(t)) for t in m["committee_only"])])
        with open(out_dir / "reveals_by_season.csv", "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["config", "season", "overlap", "n", "line_mae"])
            for c in configs:
                for y in sorted(rev[c]):
                    m = rev[c][y]
                    w.writerow([c, y, m["overlap"], m["n"], round(m["line_mae"], 6)])
        with open(out_dir / "summary.csv", "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["config", "w", "tau", "P", "group", "seasons", "top40_spearman", "line_mae", "line_exact",
                        "line_within1", "all68_spearman", "hits", "k", "reveal_seasons", "reveal_overlap",
                        "reveal_n", "reveal_line_mae"])
            params = {g[0]: g[1:4] for g in grid}
            for c in configs:
                for gname in [g for g in GROUP_NAMES if g in sg or g in rg]:
                    ys_s = [y for y in sg.get(gname, []) if y in sel[c]]
                    ys_r = [y for y in rg.get(gname, []) if y in rev[c]]
                    if not ys_s and not ys_r:
                        continue
                    a = aggregate_selection({y: sel[c][y] for y in ys_s}) if ys_s else {}
                    r = aggregate_reveals({y: rev[c][y] for y in ys_r}) if ys_r else {}
                    p = params.get(c, ("", "", ""))
                    w.writerow([c, *p, gname, a.get("seasons", 0), *(_fmt(a.get(k), 6) for k in (
                        "top40_spearman", "line_mae", "line_exact", "line_within1", "all68_spearman")),
                        a.get("hits", ""), a.get("k", ""), r.get("seasons", 0), r.get("overlap", ""),
                        r.get("n", ""), _fmt(r.get("line_mae"), 6)])

        L = ["# Power 30 backtest", ""]
        L += [f"- {k}: `{v}`" for k, v in stamp.items()]
        L += ["", "Spearman and line metrics are means of per-season values; hits are summed.",
              f"{NET} is a baseline from the Selection Sunday NET fixture: Selection Sundays it covers only "
              "(2019-26), no reveals. Its 'all' rows and head-to-head counts cover those seasons.", ""]
        L += ["## Selection Sundays", "",
              "| config | group | seasons | top-40 ρ | line MAE | exact % | within-1 % | all-68 ρ | hits |",
              "|---|---|---|---|---|---|---|---|---|"]
        for c in CONFIGS:
            for gname, ys in sg.items():
                ys = [y for y in ys if y in sel[c]]
                if not ys:
                    continue
                a = aggregate_selection({y: sel[c][y] for y in ys})
                L.append(f"| {c} | {gname} | {a['seasons']} | {a['top40_spearman']:.3f} | {a['line_mae']:.3f} | "
                         f"{100 * a['line_exact']:.1f} | {100 * a['line_within1']:.1f} | {a['all68_spearman']:.3f} | "
                         f"{a['hits']}/{a['k']} |")
        L += ["", "### Per season (top-40 ρ / line MAE / hits)", "",
              "| season | " + " | ".join(CONFIGS) + " |", "|---" * (len(CONFIGS) + 1) + "|"]
        for y in ss_years:
            L.append(f"| {y} | " + " | ".join(
                f"{sel[c][y]['top40_spearman']:.3f} / {sel[c][y]['line_mae']:.3f} / {sel[c][y]['hits']}/{sel[c][y]['k']}"
                if y in sel[c] else "—" for c in CONFIGS) + " |")
        L += ["", f"### {DEFAULT} vs each baseline (seasons where the default is better)", "",
              "| baseline | top-40 ρ wins | ties | line MAE wins | ties | seasons |", "|---|---|---|---|---|---|"]
        for b in BASELINES:
            for gname in ("all", "all ex 2021"):
                ys = [y for y in sg.get(gname, []) if y in sel[b]]
                if not ys:
                    continue
                h = head_to_head_counts({y: sel[DEFAULT][y] for y in ys}, {y: sel[b][y] for y in ys})
                L.append(f"| {b} ({gname}) | {h['spearman_wins']} | {h['spearman_ties']} | {h['mae_wins']} | "
                         f"{h['mae_ties']} | {h['seasons']} |")
        L += ["", f"### Selection misses, {DEFAULT}", "",
              "| season | hits | model in, committee out | committee in, model out |", "|---|---|---|---|"]
        for y in ss_years:
            m = sel[DEFAULT][y]
            L.append(f"| {y} | {m['hits']}/{m['k']} | {', '.join(names.get(t, str(t)) for t in m['model_only'])} | "
                     f"{', '.join(names.get(t, str(t)) for t in m['committee_only'])} |")
        L += ["", "## February reveals", "", "| config | group | seasons | top-16 overlap | line MAE |",
              "|---|---|---|---|---|"]
        for c in CONFIGS:
            for gname, ys in rg.items():
                ys = [y for y in ys if y in rev[c]]
                if not ys:
                    continue
                a = aggregate_reveals({y: rev[c][y] for y in ys})
                L.append(f"| {c} | {gname} | {a['seasons']} | {a['overlap']}/{a['n']} | {a['line_mae']:.3f} |")
        L += ["", "### Per season (overlap / line MAE)", "",
              "| season | " + " | ".join(CONFIGS) + " |", "|---" * (len(CONFIGS) + 1) + "|"]
        for y in rv_years:
            L.append(f"| {y} | " + " | ".join(f"{rev[c][y]['overlap']}/{rev[c][y]['n']} / {rev[c][y]['line_mae']:.3f}"
                                              if y in rev[c] else "—" for c in CONFIGS) + " |")
        L += ["", f"## {DEFAULT} per date", "", "| date | kind | N | pool | pillar r | VIF | H2H moves |",
              "|---|---|---|---|---|---|---|"]
        for y, kind, d, st in sorted(date_stats, key=lambda x: x[2]):
            L.append(f"| {d} | {kind} | {st['n']} | {st['pool_n']} | {st['pillar_r']:.3f} | {st['vif']:.2f} | "
                     f"{st['h2h_moves']} |")
        if len(grid) > 1:
            L += ["", "## Sweep (all seasons; summary.csv has every group)", "",
                  "| config | top-40 ρ | line MAE | all-68 ρ | hits | reveal overlap | reveal MAE |",
                  "|---|---|---|---|---|---|---|"]
            for name, *_ in grid:
                a = aggregate_selection({y: sel[name][y] for y in ss_years}) if ss_years else None
                r = aggregate_reveals({y: rev[name][y] for y in rv_years}) if rv_years else None
                L.append(f"| {name} | {_fmt(a and a['top40_spearman'])} | {_fmt(a and a['line_mae'])} | "
                         f"{_fmt(a and a['all68_spearman'])} | {a and a['hits']}/{a and a['k']} | "
                         f"{r and r['overlap']}/{r and r['n']} | {_fmt(r and r['line_mae'])} |")
        (out_dir / "report.md").write_text("\n".join(L) + "\n")

    # ------------------------------------------------------------------ leave-one-season-out
    def _write_loso(self, out_dir, stamp, grid, sel, rev, ss_years, rv_years, opt):
        folds = _floats(opt["loso_folds"], int)
        extra = [y for y in _floats(opt["loso_train_reveals"], int) if y not in folds]
        missing = [y for y in folds if y not in ss_years or y not in rv_years] + [y for y in extra if y not in rv_years]
        if missing:
            raise CommandError(f"--loso: seasons without a Selection Sunday and reveal in this run: {missing}")
        cands = [(g[0], g[1]) for g in grid]
        mae_ss = {c: {y: sel[c][y]["line_mae"] for y in sel[c]} for c in sel}
        mae_rv = {c: {y: rev[c][y]["line_mae"] for y in rev[c]} for c in rev}
        rows = loso(mae_ss, mae_rv, cands, folds, extra, opt["loso_tie_ref"])
        all_rv = folds + extra

        def full(c):
            return objective([mae_ss[c][y] for y in folds], [mae_rv[c][y] for y in all_rv])

        curve = []
        for name, w in cands:
            a = aggregate_selection({y: sel[name][y] for y in folds})
            curve.append({"config": name, "w": w, "objective": full(name), "ss_line_mae": a["line_mae"],
                          "reveal_line_mae": sum(mae_rv[name][y] for y in all_rv) / len(all_rv),
                          "top40_spearman": a["top40_spearman"], "hits": a["hits"], "k": a["k"]})
        curve.sort(key=lambda c: c["w"])
        scores = {c["config"]: c["objective"] for c in curve}
        best_name, best_w = choose(cands, scores, opt["loso_tie_ref"])
        held = sum(r["held_objective"] for r in rows) / len(rows)
        held_ss = sum(r["held_ss_mae"] for r in rows) / len(rows)

        base = {}
        for b in ("AdjEM (prior)", "WAB", "Résumé pillar"):
            base[b] = sum(fold_objective(mae_ss[b], mae_rv[b], y) for y in folds) / len(folds)
        net_ss = (sum(mae_ss[NET][y] for y in folds) / len(folds)) if all(y in mae_ss.get(NET, {}) for y in folds) \
            else None

        with open(out_dir / "loso_curve.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(curve[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(curve)
        with open(out_dir / "loso_folds.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)

        L = ["# Power 30 leave-one-season-out", ""] + [f"- {k}: `{v}`" for k, v in stamp.items()]
        L += [f"- folds: `{folds}`; reveal-only seasons always in training: `{extra}`; "
              f"tie rule: nearest w to {opt['loso_tie_ref']:g}, then lower w", "",
              "Objective = 0.5 × mean Selection Sunday top-40 line MAE + 0.5 × mean reveal line MAE "
              "(a fold: the mean of its two). Lower is better.", "",
              "## Full-sample curve (fold seasons)", "",
              "| config | w | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |",
              "|---|---|---|---|---|---|---|"]
        for c in curve:
            mark = " **(best)**" if c["config"] == best_name else ""
            L.append(f"| {c['config']}{mark} | {c['w']:g} | {c['objective']:.4f} | {c['ss_line_mae']:.4f} | "
                     f"{c['reveal_line_mae']:.4f} | {c['top40_spearman']:.4f} | {c['hits']}/{c['k']} |")
        L += ["", "## Leave one season out", "",
              "| held-out season | chosen w | training objective | held-out SS MAE | held-out reveal MAE | held-out objective |",
              "|---|---|---|---|---|---|"]
        for r in rows:
            L.append(f"| {r['season']} | {r['w']:g} | {r['train_objective']:.4f} | {r['held_ss_mae']:.4f} | "
                     f"{r['held_rv_mae']:.4f} | {r['held_objective']:.4f} |")
        L += ["", "## Pooled held-out objective vs fixed baselines (same fold seasons)", "",
              "| config | objective | SS line MAE |", "|---|---|---|",
              f"| LOSO-chosen blend | {held:.4f} | {held_ss:.4f} |"]
        for b, v in base.items():
            L.append(f"| {b} | {v:.4f} | {sum(mae_ss[b][y] for y in folds) / len(folds):.4f} |")
        if net_ss is not None:
            L.append(f"| NET (Selection Sunday only) | — | {net_ss:.4f} |")
        gap = base["Résumé pillar"] - held
        L += ["", f"LOSO blend vs résumé pillar alone: {gap:+.4f} objective MAE "
              f"({'beats' if gap >= 0.05 else 'does not beat'} it by ≥ 0.05).", ""]

        rpi_ss = [y for y in ss_years if y <= 2018]
        rpi_rv = [y for y in rv_years if y <= 2018]
        if rpi_ss:
            L += [f"## RPI era at the full-sample best w ({best_w:g}), for transparency", "",
                  "| config | SS seasons | top-40 ρ | SS line MAE | hits | reveal line MAE | objective |",
                  "|---|---|---|---|---|---|---|"]
            for c in (best_name, "AdjEM (prior)", "WAB", "Résumé pillar"):
                a = aggregate_selection({y: sel[c][y] for y in rpi_ss})
                rv_m = (sum(mae_rv[c][y] for y in rpi_rv) / len(rpi_rv)) if rpi_rv else None
                obj = objective([mae_ss[c][y] for y in rpi_ss], [mae_rv[c][y] for y in rpi_rv])
                L.append(f"| {c} | {len(rpi_ss)} | {a['top40_spearman']:.4f} | {a['line_mae']:.4f} | "
                         f"{a['hits']}/{a['k']} | {_fmt(rv_m, 4)} | {obj:.4f} |")
        (out_dir / "loso.md").write_text("\n".join(L) + "\n")
        self.stdout.write(f"LOSO: best full-sample {best_name} (objective {scores[best_name]:.4f}); "
                          f"held-out {held:.4f} vs résumé {base['Résumé pillar']:.4f}")

    # ------------------------------------------------------------------ fixed-config comparison
    def _write_compare(self, out_dir, stamp, grid, sel, rev, ss_years, rv_years, opt):
        folds = _floats(opt["loso_folds"], int)
        extra = [y for y in _floats(opt["loso_train_reveals"], int) if y not in folds]
        missing = [y for y in folds if y not in ss_years or y not in rv_years] + [y for y in extra if y not in rv_years]
        if missing:
            raise CommandError(f"--compare: seasons without a Selection Sunday and reveal in this run: {missing}")
        models = [g[0] for g in grid]
        configs = models + ["AdjEM (prior)", "WAB", "Résumé pillar"]
        ss = {c: {y: sel[c][y]["line_mae"] for y in sel[c]} for c in sel}
        rv = {c: {y: rev[c][y]["line_mae"] for y in rev[c]} for c in rev}

        def pooled(c, s_years, r_years):
            a = aggregate_selection({y: sel[c][y] for y in s_years})
            r_years = [y for y in r_years if y in rv.get(c, {})]
            obj = objective([ss[c][y] for y in s_years], [rv[c][y] for y in r_years]) if c in rv and r_years \
                else None
            rmae = (sum(rv[c][y] for y in r_years) / len(r_years)) if c in rv and r_years else None
            return obj, a["line_mae"], a["top40_spearman"], a["hits"], a["k"], rmae

        def fold_obj(c, y):
            return fold_objective(ss[c], rv[c], y) if c in rv and y in rv[c] else None

        L = ["# Power 30 fixed-config comparison", ""] + [f"- {k}: `{v}`" for k, v in stamp.items()]
        L += ["", "| config | w | SOR / WAB / GV / QS | τ | P |", "|---|---|---|---|---|"]
        for name, w, tau, pool, wt in grid:
            L.append(f"| {name} | {w:g} | {wt['w_sor']:g} / {wt['w_wab']:g} / {wt['w_gv']:g} / {wt['w_qs']:g} | "
                     f"{tau:g} | {pool} |")
        L += ["", f"Objective = 0.5 × mean Selection Sunday top-40 line MAE + 0.5 × mean reveal line MAE (lower is "
              f"better). NET era: Selection Sundays {folds}, reveals {sorted(folds + extra)}. "
              "A season's objective is the mean of its two.", "",
              "## NET era, pooled", "",
              "| config | objective | mean season objective | SS line MAE | reveal line MAE | top-40 ρ | hits |",
              "|---|---|---|---|---|---|---|"]
        for c in configs + ([NET] if all(y in ss.get(NET, {}) for y in folds) else []):
            obj, mae, rho, hits, k, rmae = pooled(c, folds, folds + extra)
            fo = [fold_obj(c, y) for y in folds]
            mfo = sum(fo) / len(fo) if None not in fo else None
            L.append(f"| {c} | {_fmt(obj, 4)} | {_fmt(mfo, 4)} | {mae:.4f} | {_fmt(rmae, 4)} | {rho:.4f} | {hits}/{k} |")
        L += ["", "## NET era, per season (objective / SS line MAE / reveal line MAE / top-40 ρ / hits)", "",
              "| season | " + " | ".join(configs + [NET]) + " |", "|---" * (len(configs) + 2) + "|"]
        for y in folds:
            cells = []
            for c in configs + [NET]:
                if y not in sel.get(c, {}):
                    cells.append("—")
                    continue
                m = sel[c][y]
                r_m = _fmt(rv[c][y], 3) if c in rv and y in rv[c] else "—"
                cells.append(f"{_fmt(fold_obj(c, y), 3) or '—'} / {m['line_mae']:.3f} / {r_m} / "
                             f"{m['top40_spearman']:.3f} / {m['hits']}/{m['k']}")
            L.append(f"| {y} | " + " | ".join(cells) + " |")

        base_obj = pooled(DEFAULT, folds, folds + extra)[0]
        L += ["", f"## Variants vs {DEFAULT} (must beat it by ≥ {opt['pass_margin']:g} objective)", "",
              "| variant | objective | gap (default − variant) | seasons better | seasons worse | verdict |",
              "|---|---|---|---|---|---|"]
        for c in models[1:]:
            obj = pooled(c, folds, folds + extra)[0]
            better = sum(fold_obj(c, y) < fold_obj(DEFAULT, y) for y in folds)
            worse = sum(fold_obj(c, y) > fold_obj(DEFAULT, y) for y in folds)
            gap = base_obj - obj
            L.append(f"| {c} | {obj:.4f} | {gap:+.4f} | {better}/{len(folds)} | {worse}/{len(folds)} | "
                     f"{'passes' if gap >= opt['pass_margin'] else 'does not pass'} |")

        L += ["", f"## Pass-bar check for {DEFAULT} (seasons of {len(folds)})", "",
              "| test | seasons |", "|---|---|"]
        for b in ("AdjEM (prior)", "WAB"):
            n = sum(fold_obj(DEFAULT, y) < fold_obj(b, y) for y in folds)
            L.append(f"| objective better than {b} | {n} |")
        if all(y in ss.get(NET, {}) for y in folds):
            n_mae = sum(ss[DEFAULT][y] < ss[NET][y] for y in folds)
            n_rho = sum(sel[DEFAULT][y]["top40_spearman"] > sel[NET][y]["top40_spearman"] for y in folds)
            L.append(f"| SS line MAE better than NET | {n_mae} |")
            L.append(f"| top-40 ρ better than NET | {n_rho} |")

        rpi_ss = [y for y in ss_years if y < min(folds)]
        rpi_rv = [y for y in rv_years if y < min(folds)]
        for title, s_years, r_years in (("RPI era", rpi_ss, rpi_rv),
                                        ("2018", [y for y in rpi_ss if y == 2018], [y for y in rpi_rv if y == 2018])):
            if not s_years:
                continue
            L += ["", f"## {title} (Selection Sundays {s_years}, reveals {r_years}), for transparency", "",
                  "| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |", "|---|---|---|---|---|---|"]
            for c in configs:
                obj, mae, rho, hits, k, rmae = pooled(c, s_years, r_years)
                L.append(f"| {c} | {_fmt(obj, 4)} | {mae:.4f} | {_fmt(rmae, 4)} | {rho:.4f} | {hits}/{k} |")
        (out_dir / "compare.md").write_text("\n".join(L) + "\n")
        self.stdout.write(f"compare: {DEFAULT} objective {base_obj:.4f} -> {out_dir / 'compare.md'}")
