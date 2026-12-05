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
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from statistics import mean

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from ncaa.analytics.power30 import build_power30
from ncaa.analytics.power30_backtest import (aggregate_reveals, aggregate_selection, head_to_head_counts,
                                             reveal_metrics, selection_sunday_metrics)
from ncaa.analytics.power30_loso import choose, fold_objective, loso, objective
from ncaa.analytics.power30_select import Config, Spec, Tables, nested, pipeline
from ncaa.analytics.resume import default_bubble_rank
from ncaa.management.commands.compute_power30 import power30_inputs
from ncaa.models import Season, Team

CACHE_VERSION = 1
COMMITTEE_DIR = Path(settings.BASE_DIR) / "ncaa" / "data" / "committee"
CUTOFF_FILE = COMMITTEE_DIR / "reveal_cutoffs.csv"


def load_reveal_cutoffs(path) -> dict:
    """{season: data_cutoff} from reveal_cutoffs.csv ('' / missing file -> {})."""
    if not path or not os.path.exists(path):
        return {}
    with open(path, newline="") as fh:
        return {int(r["season"]): date.fromisoformat(r["data_cutoff"]) for r in csv.DictReader(fh)}


def reveal_as_of(season: int, reveal_date: date, cutoffs: dict, mode: str = "cutoff") -> date:
    """As-of date for a reveal's inputs: the committee's stated data cutoff (reveal_cutoffs.csv), else the day
    before the reveal. The reveal airs early afternoon, so games dated on the reveal day were not known.
    mode "reveal-date" is the pre-fix behaviour (the leaky as-of), kept to reproduce old numbers."""
    if mode == "reveal-date":
        return reveal_date
    return cutoffs.get(season) or reveal_date - timedelta(days=1)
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
        parser.add_argument("--reveal-cutoff-file", default=str(CUTOFF_FILE),
                            help="Per-reveal data cutoffs (seasons not listed use reveal date - 1)")
        parser.add_argument("--reveal-asof", choices=("cutoff", "reveal-date"), default="cutoff",
                            help="Reveal inputs as of the data cutoff (default) or the reveal date (pre-fix)")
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
        # sequential selection with held-out checks (Task 7.4; writes select.md)
        parser.add_argument("--select", action="store_true",
                            help="Margin-cap LOSO, one weights/tau/P re-check, w LOSO, nested held-out pass bar")
        parser.add_argument("--select-caps", default="15,20,25,30,40,1000",
                            help="Margin caps C for the LOSO step; 1000 = uncapped (no clip can bind)")
        parser.add_argument("--select-base-cap", type=float, default=15.0,
                            help="C kept unless the LOSO choice beats it by --pass-margin held-out")
        parser.add_argument("--select-taus", default="0,0.15,0.30,0.45", help="H2H tau values for the re-check")
        parser.add_argument("--select-pools", default="75,100,150", help="Pool sizes P for the re-check")

    # ------------------------------------------------------------------ inputs
    def _inputs(self, season: Season, as_of: date, fp: str, opt: dict, margin_cap: float = None) -> dict:
        cap = opt["margin_cap"] if margin_cap is None else float(margin_cap)
        bubble = opt["bubble_rank"] if opt["bubble_rank"] is not None else default_bubble_rank(season.year)
        key_src = {"v": CACHE_VERSION, "data": fp, "code": self.code, "as_of": as_of.isoformat(),
                   "margin_cap": cap, "sor_rank": opt["sor_rank"], "bubble_rank": bubble,
                   "gv_rank": opt["gv_rank"]}
        key = hashlib.sha256(json.dumps(key_src, sort_keys=True).encode()).hexdigest()
        path = Path(opt["cache_dir"]) / f"{season.year}_{as_of.isoformat()}_{key[:16]}.json"
        if path.exists() and not opt["refresh"]:
            self.hits += 1
            return _from_json(json.loads(path.read_text()))
        t0 = time.time()
        inp = power30_inputs(season.year, as_of, sor_rank=opt["sor_rank"], bubble_rank=bubble,
                             gv_rank=opt["gv_rank"], margin_cap=cap)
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
        cutoffs = load_reveal_cutoffs(opt["reveal_cutoff_file"])
        for y in rv_years:
            assert len({r["reveal_date"] for r in reveals[y]}) == 1, y
            d = reveal_as_of(y, date.fromisoformat(reveals[y][0]["reveal_date"]), cutoffs, opt["reveal_asof"])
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
                 "reveal_asof": opt["reveal_asof"] + (f" ({opt['reveal_cutoff_file']})" if opt["reveal_asof"] == "cutoff"
                                                      else ""),
                 "ineligible": opt["ineligible_file"] or "none",
                 "cache": f"{self.hits} hits, {self.misses} solved ({opt['cache_dir']})",
                 "runtime_s": round(time.time() - t_start, 1)}
        names = dict(Team.objects.values_list("id", "name"))
        self._write(out_dir, stamp, configs, grid, sel, rev, ss_years, rv_years, date_stats, names)
        if opt["loso"]:
            self._write_loso(out_dir, stamp, grid, sel, rev, ss_years, rv_years, opt)
        if opt["compare"]:
            self._write_compare(out_dir, stamp, grid, sel, rev, ss_years, rv_years, opt)
        if opt["select"]:
            self._select(out_dir, stamp, seasons, fps, fields, reveals, ineligible, net, ss_years, rv_years, opt)
        glob_end = global_fingerprint()
        end_fp = hashlib.sha256("".join(
            hashlib.sha256((season_fingerprint(seasons[y]) + glob_end).encode()).hexdigest()
            for y in sorted(seasons)).encode()).hexdigest()[:16]
        if end_fp != data_fp:
            warn = (f"WARNING: the data changed during this run (fingerprint {data_fp} at start, {end_fp} at end); "
                    "inputs solved after the change may not match the start fingerprint. Rerun.")
            for f in out_dir.glob("*.md"):
                f.write_text(f.read_text() + "\n" + warn + "\n")
            self.stderr.write(warn)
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

    # ------------------------------------------------------------------ sequential selection (Task 7.4)
    def _select(self, out_dir, stamp, seasons, fps, fields, reveals, ineligible, net, ss_years, rv_years, opt):
        folds = _floats(opt["loso_folds"], int)
        extra = [y for y in _floats(opt["loso_train_reveals"], int) if y not in folds]
        missing = [y for y in folds if y not in ss_years or y not in rv_years] + [y for y in extra if y not in rv_years]
        if missing:
            raise CommandError(f"--select: seasons without a Selection Sunday and reveal in this run: {missing}")
        spec = Spec(caps=tuple(_floats(opt["select_caps"])), base_cap=opt["select_base_cap"],
                    taus=tuple(_floats(opt["select_taus"])), pools=tuple(_floats(opt["select_pools"], int)),
                    ws=tuple(_floats(opt["sweep_w"])) or Spec().ws, margin=opt["pass_margin"])
        start = Config(w=opt["resume_weight"], weights=(opt["sor_weight"], opt["wab_weight"], opt["gv_weight"]),
                       tau=opt["tau"], pool=opt["pool_size"], cap=float(opt["margin_cap"]))
        cutoffs = load_reveal_cutoffs(opt["reveal_cutoff_file"])
        dates = {"ss": {y: seasons[y].selection_sunday_date for y in ss_years},
                 "rv": {y: reveal_as_of(y, date.fromisoformat(reveals[y][0]["reveal_date"]), cutoffs,
                                        opt["reveal_asof"]) for y in rv_years}}
        memo_in, memo = {}, {}

        def inputs(y, d, cap):
            if (y, d, cap) not in memo_in:
                memo_in[(y, d, cap)] = self._inputs(seasons[y], d, fps[y], opt, margin_cap=cap)
            return memo_in[(y, d, cap)]

        def metrics(kind, y, order):
            if kind == "ss":
                return selection_sunday_metrics(order, fields[y], ineligible=ineligible[y])
            return reveal_metrics(order, reveals[y])

        def evaluate(cfg):
            if cfg not in memo:
                out = {"ss": {}, "rv": {}}
                for kind, ds in dates.items():
                    for y, d in ds.items():
                        inp = inputs(y, d, cfg.cap)
                        rows, _ = build_power30(inp["teams"], inp["wins"], pool_size=cfg.pool, w_resume=cfg.w,
                                                tau=cfg.tau, w_sor=cfg.weights[0], w_wab=cfg.weights[1],
                                                w_gv=cfg.weights[2])
                        out[kind][y] = metrics(kind, y, [r["team_id"] for r in rows])
                memo[cfg] = out
            return memo[cfg]

        base = {n: {"ss": {}, "rv": {}} for n in ("AdjEM (prior)", "WAB", NET)}
        for kind, ds in dates.items():
            for y, d in ds.items():
                played = {t: v for t, v in inputs(y, d, float(spec.base_cap))["teams"].items() if v["games"]}
                orders = {"AdjEM (prior)": _desc({t: v["adj_em_prior"] for t, v in played.items()}),
                          "WAB": _desc({t: v["wab"] for t, v in played.items()})}
                if kind == "ss" and net.get(y):
                    orders[NET] = sorted(net[y], key=lambda t: (net[y][t], t))
                for n, o in orders.items():
                    base[n][kind][y] = metrics(kind, y, o)

        tb = Tables(evaluate, extra)
        t0 = time.time()
        final, trace = pipeline(tb, start, folds, spec)
        nest = nested(tb, start, folds, spec)
        self._write_select(out_dir, stamp, tb, spec, start, final, trace, nest, base, folds, extra,
                           ss_years, rv_years, len(memo), time.time() - t0)

    def _write_select(self, out_dir, stamp, tb, spec, start, final, trace, nest, base, folds, extra,
                      ss_years, rv_years, n_configs, secs):
        rv_all = folds + extra
        rpi_ss = [y for y in ss_years if y < min(folds)]
        rpi_rv = [y for y in rv_years if y < min(folds)]
        wnames = {tuple(ws): n for n, ws in spec.weight_sets}

        def lbl(c):
            return c.label().replace("/".join(f"{x:.3g}" for x in c.weights),
                                     wnames.get(tuple(c.weights), "/".join(f"{x:.3g}" for x in c.weights)))

        def agg(src, s_years, r_years):
            s = [src["ss"][y] for y in s_years if y in src["ss"]]
            r = [src["rv"][y]["line_mae"] for y in r_years if y in src["rv"]]
            return {"obj": objective([m["line_mae"] for m in s], r) if r else None,
                    "ss": mean(m["line_mae"] for m in s), "rv": mean(r) if r else None,
                    "rho": mean(m["top40_spearman"] for m in s), "hits": sum(m["hits"] for m in s),
                    "k": sum(m["k"] for m in s)}

        def cells(a):
            return (f"{_fmt(a['obj'], 4)} | {a['ss']:.4f} | {_fmt(a['rv'], 4)} | {a['rho']:.4f} | "
                    f"{a['hits']}/{a['k']}")

        def held(src, y):
            return 0.5 * src["ss"][y]["line_mae"] + 0.5 * src["rv"][y]["line_mae"]

        def bw(c, cur):
            b = sum(tb.season(c, y) < tb.season(cur, y) - 1e-12 for y in folds)
            w = sum(tb.season(c, y) > tb.season(cur, y) + 1e-12 for y in folds)
            return f"{b} / {w}"

        def cand_table(cands, cur, title):
            out = [f"**{title}** — NET era pooled (7 Selection Sundays, {len(rv_all)} reveals); held-out column = "
                   "mean of the 7 season objectives (no selection, so these are fixed-config numbers).", "",
                   "| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits | mean season objective | "
                   "better / worse vs current |", "|---|---|---|---|---|---|---|---|"]
            for c in cands:
                tag = " (current)" if c == cur else ""
                out.append(f"| {lbl(c)}{tag} | {cells(agg(tb.evaluate(c), folds, rv_all))} | "
                           f"{tb.held(c, folds):.4f} | {'—' if c == cur else bw(c, cur)} |")
            out += ["", "Per season (objective / SS MAE / reveal MAE / top-40 ρ / hits):", "",
                    "| season | " + " | ".join(lbl(c) for c in cands) + " |", "|---" * (len(cands) + 1) + "|"]
            for y in folds:
                out.append(f"| {y} | " + " | ".join(
                    f"{tb.season(c, y):.3f} / {tb.ss(c, y):.2f} / {tb.rv(c, y):.3f} / "
                    f"{tb.evaluate(c)['ss'][y]['top40_spearman']:.3f} / {tb.evaluate(c)['ss'][y]['hits']}"
                    for c in cands) + " |")
            for y in extra:
                out.append(f"| {y} (reveal only) | " + " | ".join(f"— / — / {tb.rv(c, y):.3f} / — / —"
                                                                   for c in cands) + " |")
            out += ["", "RPI era, for transparency (Selection Sundays 2012–18, reveals 2017–18):", "",
                    "| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |", "|---|---|---|---|---|---|"]
            for c in cands:
                out.append(f"| {lbl(c)} | {cells(agg(tb.evaluate(c), rpi_ss, rpi_rv))} |")
            return out

        L = ["# Power 30 selection with held-out checks (Task 7.4)", ""] + [f"- {k}: `{v}`" for k, v in stamp.items()]
        L += [f"- start: `{lbl(start)}`; folds {folds}; reveal-only training seasons {extra}; "
              f"adoption margin {spec.margin:g}; {n_configs} configs evaluated in {secs:.0f}s",
              "- C = 1000 stands for uncapped: no clip can bind (game value is z-scored, so the scale is irrelevant).",
              "", "Objective = 0.5 × mean SS top-40 line MAE + 0.5 × mean reveal line MAE (lower is better). "
              "A season's objective is the mean of its two; held-out objective = mean over held-out seasons.", ""]

        c = trace["cap"]
        L += ["## Step 1 — margin cap C, leave one season out", ""]
        L += cand_table(c["cands"], c["fixed"], "Candidates")
        L += ["", "| held-out season | C chosen on the other 6 | training objective | held-out objective | "
              f"fixed C {spec.base_cap:g} held-out |", "|---|---|---|---|---|"]
        for r in c["rows"]:
            L.append(f"| {r['season']} | {r['cfg'].cap:g} | {r['train']:.4f} | {r['held']:.4f} | "
                     f"{tb.season(c['fixed'], r['season']):.4f} |")
        L += ["", f"Pooled held-out: LOSO-chosen C {c['held']:.4f} vs fixed C {spec.base_cap:g} {c['fixed_held']:.4f} "
              f"(gap {c['fixed_held'] - c['held']:+.4f}). **Adopted C = {c['chosen'].cap:g}**"
              + ("" if c["adopted"] else f" (did not beat fixed C {spec.base_cap:g} by ≥ {spec.margin:g}; reverted)")
              + ".", ""]

        L += ["## Step 2 — one re-check of weights, τ, P under the adopted C", "",
              f"Rule as in 7.3: the best challenger is adopted only if it beats the current config by ≥ {spec.margin:g} "
              "full NET-era objective. The held-out line applies the same rule on each fold's training seasons.", ""]
        for name, info in trace["recheck"]:
            L += [f"### {name}", ""]
            cur = info["cands"][0]
            L += cand_table(info["cands"], cur, "Candidates")
            if info["best"] is not None:
                L += ["", f"Best challenger {lbl(info['best'])}: {info['gap']:+.4f} vs current. "
                      f"**Adopted: {lbl(info['chosen'])}**."]
            if info["held_rows"]:
                h = mean(r["held"] for r in info["held_rows"])
                picks = ", ".join(f"{r['season']}: {'current' if r['cfg'] == cur else lbl(r['cfg'])}"
                                  for r in info["held_rows"])
                L += [f"Held-out view: rule applied per fold → {picks}; pooled held-out {h:.4f} vs current "
                      f"{tb.held(cur, folds):.4f}."]
            L.append("")

        wst = trace["w"]
        L += ["## Step 3 — experiment 9: w sweep, leave one season out", ""]
        L += ["| w | objective | SS line MAE | reveal line MAE | top-40 ρ | hits | mean season objective |",
              "|---|---|---|---|---|---|---|"]
        for cw in wst["cands"]:
            L.append(f"| {cw.w:g} | {cells(agg(tb.evaluate(cw), folds, rv_all))} | {tb.held(cw, folds):.4f} |")
        L += ["", "| held-out season | w chosen on the other 6 | training objective | held-out objective | "
              "résumé alone held-out |", "|---|---|---|---|---|"]
        for r in wst["rows"]:
            L.append(f"| {r['season']} | {r['cfg'].w:g} | {r['train']:.4f} | {r['held']:.4f} | "
                     f"{tb.season(wst['alone'], r['season']):.4f} |")
        L += ["", f"Pooled held-out: LOSO blend {wst['held']:.4f} vs résumé alone {wst['alone_held']:.4f} "
              f"(gap {wst['alone_held'] - wst['held']:+.4f}). **Power weight "
              f"{'adopted: w = ' + format(wst['chosen'].w, 'g') if wst['adopted'] else 'stays 0 (w = 1)'}**.", ""]

        L += ["## Step 4 — final config and held-out pass bar", "", f"**Final config: {lbl(final)}**", "",
              "Held-out numbers: the whole pipeline (steps 1–3, with leave-one-season-out inside steps 1 and 3) is "
              "rerun on each fold's other six seasons plus the 2020 reveal; its config is scored on the held-out "
              "season. Baselines involve no selection.", "",
              "| held-out season | config chosen on the other 6 | objective | SS MAE | reveal MAE | top-40 ρ | hits | "
              "AdjEM obj | WAB obj | NET SS MAE | NET ρ |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        n_adj = n_wab = n_mae = n_rho = 0
        for r in nest:
            y, cfg = r["season"], r["cfg"]
            m = tb.evaluate(cfg)["ss"][y]
            a, wv = held(base["AdjEM (prior)"], y), held(base["WAB"], y)
            nm = base[NET]["ss"][y]
            n_adj += r["held"] < a
            n_wab += r["held"] < wv
            n_mae += m["line_mae"] < nm["line_mae"]
            n_rho += m["top40_spearman"] > nm["top40_spearman"]
            same = " (= final)" if cfg == final else ""
            L.append(f"| {y} | {lbl(cfg)}{same} | {r['held']:.4f} | {m['line_mae']:.2f} | {tb.rv(cfg, y):.3f} | "
                     f"{m['top40_spearman']:.3f} | {m['hits']}/{m['k']} | {a:.4f} | {wv:.4f} | "
                     f"{nm['line_mae']:.2f} | {nm['top40_spearman']:.3f} |")
        hs = [tb.evaluate(r["cfg"])["ss"][r["season"]] for r in nest]
        held_obj = mean(r["held"] for r in nest)
        L += ["", "| pooled held-out | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |", "|---|---|---|---|---|---|",
              f"| Power 30 (nested) | {held_obj:.4f} | {mean(m['line_mae'] for m in hs):.4f} | "
              f"{mean(tb.rv(r['cfg'], r['season']) for r in nest):.4f} | {mean(m['top40_spearman'] for m in hs):.4f} | "
              f"{sum(m['hits'] for m in hs)}/{sum(m['k'] for m in hs)} |"]
        for n in ("AdjEM (prior)", "WAB"):
            a = agg(base[n], folds, folds)
            L.append(f"| {n} | {mean(held(base[n], y) for y in folds):.4f} | {a['ss']:.4f} | {a['rv']:.4f} | "
                     f"{a['rho']:.4f} | {a['hits']}/{a['k']} |")
        a = agg(base[NET], folds, [])
        L.append(f"| NET (Selection Sunday only) | — | {a['ss']:.4f} | — | {a['rho']:.4f} | {a['hits']}/{a['k']} |")
        L += ["", f"Pass bar (seasons of {len(folds)}, held-out): objective better than AdjEM {n_adj}, than WAB {n_wab}; "
              f"SS line MAE better than NET {n_mae}; top-40 ρ better than NET {n_rho}.", "",
              "In-sample numbers for the final config (not used for claims):", "",
              "| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |", "|---|---|---|---|---|---|",
              f"| {lbl(final)} | {cells(agg(tb.evaluate(final), folds, rv_all))} |", "",
              "RPI era, for transparency:", "",
              "| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |", "|---|---|---|---|---|---|",
              f"| {lbl(final)} | {cells(agg(tb.evaluate(final), rpi_ss, rpi_rv))} |"]
        for n in ("AdjEM (prior)", "WAB"):
            L.append(f"| {n} | {cells(agg(base[n], rpi_ss, rpi_rv))} |")
        (out_dir / "select.md").write_text("\n".join(L) + "\n")
        self.stdout.write(f"select: final {lbl(final)}; nested held-out {held_obj:.4f} -> {out_dir / 'select.md'}")
