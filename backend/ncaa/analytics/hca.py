"""
Home-court advantage blend for the season in progress.

Early in a season the ratings are compressed, so "actual margin minus rating-expected
margin" reads high (about 5 points in early December against 3.5-3.7 at season end).
compute_hca therefore blends the season in progress toward the average of the last
three completed seasons, which counts as PRIOR_GAMES home games:

    (n x this season + PRIOR_GAMES x prior) / (n + PRIOR_GAMES)

n is the number of home games in this season's estimate. A completed season's stored
value is never recomputed.
"""

from ncaa.models import NationalAverages

PRIOR_GAMES = 1800
PRIOR_SEASONS = 3


def blend_hca(current: float, n_games: int, prior: float, prior_games: int = PRIOR_GAMES) -> float:
    return (n_games * current + prior_games * prior) / (n_games + prior_games)


def prior_hca(season_year: int) -> float | None:
    """Mean stored HCA of the last PRIOR_SEASONS seasons before `season_year`; None when there are none."""
    values = list(
        NationalAverages.objects
        .filter(season__year__lt=season_year, hca_points__isnull=False)
        .order_by("-season__year")
        .values_list("hca_points", flat=True)[:PRIOR_SEASONS]
    )
    return sum(values) / len(values) if values else None
