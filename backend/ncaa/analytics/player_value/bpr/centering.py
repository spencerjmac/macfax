"""
NCAA MPR has a fixed zero: the minutes-weighted D-I mean (the NBA rule, nba_compute_native_bpr).

Before 2026-11-29 a season's possession-weighted D-I mean MPR ran +0.5 to +3.9: the final MPR is RAPM shrunk
toward a box-score prior, and the box model trains on Evan Miya's published ratings, an external scale with a
positive mean, so the level drifted season to season. W.Add's replacement level is a fixed constant applied to
every season, and next-season priors and projections read last season's stored values, so the drift leaked into
dollars and projections.

Two parts:
- Evan Miya training targets are demeaned per season (pipeline._load_em_box_training_data), so the box model
  learns a zero-centered scale.
- center_season(): after a season's MPR is written (write-time caps applied), every stored O and D field
  (final, baseline RAPM, box, prior mean, preseason) loses its own minutes-weighted (mpg x gp) D-I mean, so each
  has a zero D-I mean; bpr and box_bpr are re-summed. compute_ncaa_bpr runs it last; center_ncaa_mpr runs it as a
  final pass over seasons. A second pass subtracts ~0 (idempotent up to rounding).
"""
from __future__ import annotations

import logging

from django.db import transaction

logger = logging.getLogger(__name__)

# (offense, defense) pairs; every field is centered on its own minutes-weighted D-I mean
FIELD_PAIRS = (
    ("obpr", "dbpr"),
    ("baseline_obpr", "baseline_dbpr"),
    ("box_obpr", "box_dbpr"),
    ("prior_mean_obpr", "prior_mean_dbpr"),
    ("preseason_obpr", "preseason_dbpr"),
)
FIELDS = tuple(f for pair in FIELD_PAIRS for f in pair)


def demean_weighted(values: list[float], weights: list[float]) -> list[float]:
    """values minus their weighted mean (unchanged when the weights sum to 0). EM training targets, per season."""
    tw = sum(weights)
    if not values or tw <= 0:
        return list(values)
    m = sum(v * w for v, w in zip(values, weights)) / tw
    return [v - m for v in values]


def season_means(season_year: int, rows=None) -> dict[str, float | None]:
    """Minutes-weighted (mpg x gp) mean of each field over the season's D-I team rows (None: no values)."""
    from ncaa.models import PlayerSeasonStats
    from ncaa.utils.d1 import d1_q

    if rows is None:
        rows = list(PlayerSeasonStats.objects.filter(d1_q(season_year, "team"), season__year=season_year)
                    .only("id", "mpg", "gp", *FIELDS))
    out = {}
    for f in FIELDS:
        num = den = 0.0
        for r in rows:
            v, w = getattr(r, f), (r.mpg or 0.0) * (r.gp or 0)
            if v is not None and w > 0:
                num += v * w
                den += w
        out[f] = num / den if den else None
    return out


def center_season(season_year: int) -> dict[str, float]:
    """Subtract each field's minutes-weighted D-I mean from every row of the season (D-I and not). Returns the means."""
    from ncaa.models import PlayerSeasonStats
    from ncaa.utils.d1 import d1_q

    d1_ids = set(PlayerSeasonStats.objects.filter(d1_q(season_year, "team"), season__year=season_year)
                 .values_list("id", flat=True))
    rows = list(PlayerSeasonStats.objects.filter(season__year=season_year))
    means = season_means(season_year, [r for r in rows if r.id in d1_ids])
    shift = {f: m for f, m in means.items() if m is not None}
    if not shift:
        return {}
    for r in rows:
        for f, m in shift.items():
            v = getattr(r, f)
            if v is not None:
                setattr(r, f, round(v - m, 4))
        if r.obpr is not None and r.dbpr is not None:
            r.bpr = round(r.obpr + r.dbpr, 4)
        if r.box_obpr is not None and r.box_dbpr is not None:
            r.box_bpr = round(r.box_obpr + r.box_dbpr, 4)
    with transaction.atomic():
        PlayerSeasonStats.objects.bulk_update(rows, list(FIELDS) + ["bpr", "box_bpr"], batch_size=500)
    logger.info("[BPR] centered %s: subtracted minutes-weighted D-I means %s", season_year,
                ", ".join(f"{k}={v:+.4f}" for k, v in shift.items()))
    return {k: round(v, 4) for k, v in shift.items()}
