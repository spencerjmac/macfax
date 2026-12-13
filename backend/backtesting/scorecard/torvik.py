"""
Torvik daily team-rating bundles (barttorvik.com/timemachine/bundles/<YEAR>_team_results_daily.zip), read from a
local cache outside the repo. Private benchmark only: nothing read here is written to the database or committed.

A file dated D includes D's games (checked: a team that opened on D shows a 1-0 record in D's file), so a game on
day D is forecast from the file dated D-1.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

# Torvik's name for a school (at the time) -> our Team.name, where normalised names differ.
ALIASES = {
    "Arkansas Little Rock": "Little Rock",
    "College of Charleston": "Charleston",
    "Detroit": "Detroit Mercy",
    "Houston Baptist": "Houston Christian",
    "IPFW": "Purdue Fort Wayne",
    "Fort Wayne": "Purdue Fort Wayne",
    "IUPUI": "IU Indy",
    "LIU Brooklyn": "LIU",
    "Louisiana Lafayette": "Louisiana",
    "McNeese St.": "McNeese",
    "North Carolina St.": "NC State",
    "St. Francis NY": "St. Francis Brooklyn",
    "St. Francis PA": "Saint Francis",
    "Dixie St.": "Utah Tech",
    "Texas A&M Commerce": "East Texas A&M",
}

FIELDS = ("adjoe", "adjde", "adjt", "wab")


def _norm(s: str) -> str:
    s = s.lower().replace("&", "and").replace("state", "st").replace("saint", "st")
    return re.sub(r"[^a-z0-9]", "", s)


@dataclass
class TorvikSeason:
    year: int
    dates: np.ndarray            # ordinal dates of the daily files, ascending
    values: dict                 # field -> (dates, teams) array, NaN where the team is absent that day
    games: np.ndarray            # (dates, teams) wins + losses in the record column
    avg_eff: np.ndarray          # per date: mean of adjoe and adjde over every team in the file
    unmatched_torvik: list       # Torvik names not mapped to a team in our D-I set (not D-I here that season)
    unmatched_ours: list         # our D-I teams with no Torvik row


def bundle_path(cache_dir: Path, year: int) -> Path:
    return Path(cache_dir) / f"{year}_team_results_daily.zip"


def name_map(team_ids: list[int]) -> dict[str, int]:
    """Torvik names -> team id for the given D-I set: KenPom name file, then aliases, then normalised names."""
    import yaml
    from ncaa.models import Team
    teams = {t.id: t for t in Team.objects.filter(id__in=team_ids)}
    by_norm: dict[str, set] = {}
    for t in teams.values():
        for v in (t.name, t.slug.replace("-", " ")):
            by_norm.setdefault(_norm(v), set()).add(t.id)
    by_name = {t.name: t.id for t in teams.values()}
    kp_file = Path(__file__).resolve().parents[2] / "mappings" / "kenpom_team_names.yml"
    kp = yaml.safe_load(kp_file.read_text())
    by_slug = {t.slug: t.id for t in teams.values()}
    return {"__by_norm__": by_norm, "__by_name__": by_name, "__kp__": kp, "__by_slug__": by_slug}


def _resolve(name: str, m: dict) -> int | None:
    if name in m["__kp__"] and m["__kp__"][name] in m["__by_slug__"]:
        return m["__by_slug__"][m["__kp__"][name]]
    if name in ALIASES and ALIASES[name] in m["__by_name__"]:
        return m["__by_name__"][ALIASES[name]]
    c = m["__by_norm__"].get(_norm(name), set())
    return next(iter(c)) if len(c) == 1 else None


def load_season(cache_dir: Path, year: int, team_ids: list[int]) -> TorvikSeason:
    z = zipfile.ZipFile(bundle_path(cache_dir, year))
    rows = list(csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8")))
    m = name_map(team_ids)
    index = {t: i for i, t in enumerate(team_ids)}
    names = sorted({r["team"] for r in rows})
    resolved = {n: _resolve(n, m) for n in names}
    dates = sorted({r["date"] for r in rows})
    ords = np.array([date(int(d[:4]), int(d[4:6]), int(d[6:])).toordinal() for d in dates], np.int64)
    di = {d: i for i, d in enumerate(dates)}
    vals = {f: np.full((len(dates), len(team_ids)), np.nan) for f in FIELDS}
    games = np.full((len(dates), len(team_ids)), np.nan)
    sums = np.zeros(len(dates))
    cnt = np.zeros(len(dates))
    for r in rows:
        k = di[r["date"]]
        o, d_ = float(r["adjoe"]), float(r["adjde"])
        sums[k] += o + d_
        cnt[k] += 2
        tid = resolved[r["team"]]
        if tid is None or tid not in index:
            continue
        j = index[tid]
        for f in FIELDS:
            vals[f][k, j] = float(r[f])
        w, l_ = r["record"].split("-")
        games[k, j] = int(w) + int(l_)
    mapped = {v for v in resolved.values() if v in index}
    return TorvikSeason(
        year=year, dates=ords, values=vals, games=games, avg_eff=sums / np.maximum(cnt, 1),
        unmatched_torvik=sorted(n for n, v in resolved.items() if v is None or v not in index),
        unmatched_ours=sorted(t for t in team_ids if t not in mapped))


def file_for_day(ts: TorvikSeason, day: int, max_lag: int = 3) -> int | None:
    """Index of the file to use for games on ordinal day `day`: the latest dated day-1 or earlier, at most
    max_lag days before day-1; None if there is none."""
    k = int(np.searchsorted(ts.dates, day - 1, side="right")) - 1
    if k < 0 or (day - 1) - ts.dates[k] > max_lag:
        return None
    return k


def file_on_or_before(ts: TorvikSeason, day: int) -> int | None:
    k = int(np.searchsorted(ts.dates, day, side="right")) - 1
    return None if k < 0 else k
