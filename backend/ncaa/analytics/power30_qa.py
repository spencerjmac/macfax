"""
Power 30 QA alerts (approved 2026-11-30). Alerts never block a run.

Compared with the previous stored date of the season:
- median |Δrank| over the current top 30 (teams with a previous rank) above 4 (Nov-Jan) or 3 (Feb on);
- top-30 turnover (teams entering the top 30) above 8;
- any move of 15+ places for a team in the top 10 of either date (into or out of the top 10).

Alerts apply to as-of dates on or after Dec 1. Earlier runs raise none: metrics["informational"] is True and
what would have fired is kept in metrics["informational_flags"].
"""

from statistics import median

from ncaa.analytics import power30_config as cfg


def qa_check(prev_ranks: dict, cur_order: list, as_of) -> tuple:
    """prev_ranks: {team_id: rank} at the previous stored date ({} for the first date).
    Returns (metrics dict, list of flag strings)."""
    if not prev_ranks:
        return {"compared": False}, []
    cur = {t: i for i, t in enumerate(cur_order, start=1)}
    top = cur_order[:cfg.QA_TOP]
    deltas = [abs(cur[t] - prev_ranks[t]) for t in top if t in prev_ranks]
    prev_top = {t for t, r in prev_ranks.items() if r <= cfg.QA_TOP}
    turnover = len(set(top) - prev_top)
    moves = []
    for t in set(cur) & set(prev_ranks):
        a, b = prev_ranks[t], cur[t]
        if (a <= cfg.QA_TOP_SMALL or b <= cfg.QA_TOP_SMALL) and abs(a - b) >= cfg.QA_TOP10_MOVE:
            moves.append({"team_id": t, "from": a, "to": b})
    moves.sort(key=lambda m: (-abs(m["from"] - m["to"]), min(m["from"], m["to"])))
    med = median(deltas) if deltas else None
    limit = cfg.median_delta_limit(as_of)
    metrics = {"compared": True, "median_delta_top30": med, "median_delta_limit": limit,
               "turnover_top30": turnover, "turnover_limit": cfg.QA_TURNOVER, "top10_moves": moves,
               "top10_move_limit": cfg.QA_TOP10_MOVE}
    flags = []
    if med is not None and med > limit:
        flags.append(f"median |Δrank| top 30 = {med:g} > {limit}")
    if turnover > cfg.QA_TURNOVER:
        flags.append(f"top-30 turnover = {turnover} > {cfg.QA_TURNOVER}")
    for m in moves:
        flags.append(f"top-10 move: team {m['team_id']} {m['from']}→{m['to']}")
    metrics["informational"] = not cfg.qa_applies(as_of)
    if metrics["informational"]:
        metrics["informational_flags"], flags = flags, []
    return metrics, flags
