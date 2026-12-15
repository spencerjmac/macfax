"""
ADJ-0 check 2(e): the box formula's possessions against possessions counted from ESPN play-by-play.

Read-only on the database. The play-by-play is fetched from ESPN's public summary endpoint for a seeded sample
of D-I v D-I games per season (the local DB holds no GamePlay table: migration 0086 is not applied there, and
the older stints are not a usable source) and cached, reduced to the box events, under --out-dir.

PBP possessions: the box events (shots, free throws, turnovers, rebounds; sync_ncaa_pbp._classify_play) in clock
order (period, clock counting down, sequenceNumber), one possession for each run of consecutive events by the
same team, a new run at every period start. The team with a rebound is the team with the ball, so a missed
shot and the defensive rebound are two runs. This is the method of the 3.1 audit (order_poss.py). It misses a
possession that has no recorded event and counts a held-ball or dead-ball sequence as the box events show it,
so it is an independent count, not ground truth; the report says so.
"""

from __future__ import annotations

import gzip
import json
import random
from collections import Counter
from pathlib import Path

import numpy as np

SEED = 2026_12_15
PER_SEASON = 50
SEASONS = tuple(range(2015, 2027))


def event_key(p: dict):
    """Clock order: period, then the clock counting down, then sequenceNumber."""
    from ncaa.management.commands.sync_ncaa_pbp import _clock_remaining, play_seq_key
    return (int((p.get("period") or {}).get("number") or 0),
            -_clock_remaining((p.get("clock") or {}).get("displayValue")), play_seq_key(p))


def reduce_summary(summ: dict) -> dict | None:
    """The box events of a summary, in clock order, plus the two teams' ESPN ids and final scores."""
    from ncaa.management.commands.sync_ncaa_pbp import _classify_play
    plays = summ.get("plays") or []
    comps = ((summ.get("header") or {}).get("competitions") or [{}])[0].get("competitors") or []
    if not plays or len(comps) != 2:
        return None
    teams = {str(c["team"]["id"]): {"home": c.get("homeAway") == "home", "score": int(c.get("score") or 0)}
             for c in comps}
    ev = []
    for p in sorted(plays, key=event_key):
        c = _classify_play(p)
        if c:
            ev.append([int((p.get("period") or {}).get("number") or 0), c[0], c[1]])
    return {"teams": teams, "events": ev}


def count_possessions(events: list) -> dict:
    """Runs of consecutive events by one team (a new run at every period start), per ESPN team id; plus the
    box-formula possessions from the same events (fga - oreb + tov + 0.44 fta), per team."""
    runs: Counter = Counter()
    last = (None, None)
    box: dict = {}
    for period, key, team in events:
        if (period, team) != last:
            runs[team] += 1
        last = (period, team)
        b = box.setdefault(team, Counter())
        if key in ("fgm2", "fgm3", "fga_miss"):
            b["fga"] += 1
        elif key in ("ftm", "fta_miss"):
            b["fta"] += 1
        else:
            b[key] += 1
    formula = {t: b["fga"] - b["oreb"] + b["tov"] + 0.44 * b["fta"] for t, b in box.items()}
    return {"runs": dict(runs), "formula_from_events": formula,
            "fga": {t: b["fga"] for t, b in box.items()}}


def sample_games(season: int, n: int = PER_SEASON) -> list:
    """Seeded sample of D-I v D-I games with a box row for both teams and a played final."""
    from django.db.models import Q
    from ncaa.models import Game, Season, TeamGameStats
    from ncaa.utils.d1 import d1_q
    from ncaa.utils.played_games import played_games_q
    s = Season.objects.get(year=season)
    ids = sorted(Game.objects.filter(
        Q(season_year=season, status="final", home_score__isnull=False) & played_games_q()
        & d1_q(s, "home_team") & d1_q(s, "away_team")).values_list("id", flat=True))
    have = Counter(TeamGameStats.objects.filter(game_id__in=ids, fga__gt=0).values_list("game_id", flat=True))
    ids = [g for g in ids if have[g] == 2]
    random.Random(SEED + season).shuffle(ids)
    return ids[:n]


def run(out_dir: Path, seasons=SEASONS, per_season: int = PER_SEASON, sleep: float = 1.0, log=print) -> list[dict]:
    from ncaa.espn_event_matching import resolve_games, scoreboard_day_entries
    from ncaa.models import Game, TeamExternalId, TeamGameStats
    from ncaa.utils.ncaa_api import ESPNAPIClient

    out_dir = Path(out_dir)
    cache = out_dir / "pbp_reduced"
    cache.mkdir(parents=True, exist_ok=True)
    client = ESPNAPIClient(rate_limit_delay=sleep)
    espn_of = {t: e for t, e in TeamExternalId.objects.filter(source="espn").values_list("team_id", "external_id")}
    espn_ids = frozenset(espn_of.values())
    rows = []
    for season in seasons:
        gids = sample_games(season, per_season)
        games = list(Game.objects.filter(id__in=gids))
        events = {}
        if season <= 2025:
            events = {g.id: g.source_game_id for g in games}
        else:   # NCAA-sourced games carry no ESPN event id: match them on the scoreboard as sync_ncaa_pbp does
            matches = resolve_games(games, espn_of, espn_ids, scoreboard_day_entries(client))
            events = {pk: m.event_id for pk, m in matches.items() if m.ok}
        log(f"{season}: sampled {len(gids)}, event ids for {len(events)}")
        for g in games:
            ev_id = events.get(g.id)
            if not ev_id:
                continue
            f = cache / f"{g.id}.json.gz"
            if f.exists():
                red = json.loads(gzip.open(f, "rt").read())
            else:
                summ = client.get_summary(str(ev_id))
                red = reduce_summary(summ) if summ else None
                if red is None:
                    rows.append({"season": season, "game_id": g.id, "event_id": ev_id, "ok": False})
                    continue
                with gzip.open(f, "wt") as fh:
                    fh.write(json.dumps(red))
            cnt = count_possessions(red["events"])
            tgs = {t.team_id: t for t in TeamGameStats.objects.filter(game=g)}
            for team_id, t in tgs.items():
                e = espn_of.get(team_id)
                if e not in red["teams"]:
                    continue
                if red["teams"][e]["score"] != t.pts:      # a side mismatch or a score mismatch: not comparable
                    continue
                rows.append({
                    "season": season, "game_id": g.id, "event_id": ev_id, "ok": True, "team_id": team_id,
                    "ot": bool(g.went_to_ot), "neutral": bool(g.neutral_site),
                    "box_fga": t.fga, "pbp_fga": cnt["fga"].get(e, 0),
                    "box_poss": t.fga - t.oreb + t.tov + 0.44 * t.fta,
                    "pbp_formula": cnt["formula_from_events"].get(e, 0.0),
                    "pbp_runs": cnt["runs"].get(e, 0),
                })
        log(f"{season}: {sum(1 for r in rows if r['season'] == season and r['ok'])} team-games")
    return rows


def summarise(rows: list[dict]) -> dict:
    """Per season and pooled: mean box possessions per team-game, mean PBP runs, mean difference (runs - box),
    SD of the difference, share of games where the PBP feed has the box's field-goal attempts (pbp_fga == box_fga),
    and the same for the events' own formula, which isolates feed completeness from the possession method."""
    ok = [r for r in rows if r["ok"]]
    out = {}
    for key, sel in [(s, [r for r in ok if r["season"] == s]) for s in sorted({r["season"] for r in ok})] + [("all", ok)]:
        if not sel:
            continue
        box = np.array([r["box_poss"] for r in sel])
        runs = np.array([r["pbp_runs"] for r in sel], float)
        form = np.array([r["pbp_formula"] for r in sel])
        full = np.array([r["pbp_fga"] == r["box_fga"] for r in sel])
        d = runs - box
        # games where the feed is complete (same FGA as the box): the method comparison without feed gaps
        cd = d[full]
        out[key] = {"team_games": len(sel), "games": len({r["game_id"] for r in sel}),
                    "box_mean": float(box.mean()), "runs_mean": float(runs.mean()),
                    "diff_mean": float(d.mean()), "diff_median": float(np.median(d)), "within_3": float((np.abs(d) <= 3).mean()), "diff_sd": float(d.std(ddof=1)), "diff_mae": float(np.abs(d).mean()),
                    "ratio": float(runs.sum() / box.sum()),
                    "feed_formula_minus_box": float((form - box).mean()),
                    "feed_complete_share": float(full.mean()),
                    "complete_diff_mean": float(cd.mean()) if len(cd) else None,
                    "complete_diff_sd": float(cd.std(ddof=1)) if len(cd) > 1 else None,
                    "complete_ratio": float(runs[full].sum() / box[full].sum()) if full.any() else None}
    return out
