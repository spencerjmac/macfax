"""
Configuration constants for CBB Analytics
"""

# Four Factor Index Configuration
# SCALE controls the spread of the 0-100 distribution
# Higher SCALE = more spread out values (more teams at extremes)
# Lower SCALE = more compressed values (teams clustered near 50)
# Default: 20 (provides good separation while keeping outliers within bounds)
FOUR_FACTOR_SCALE = 20

# Four Factor Weights: the single source for every Four Factor Index (team ffi_adj/ffi_raw in
# compute_four_factor_index; player on_court_ffi and four_factor_impact_index).
# Hand-tuned for college basketball, not fitted (train_four_factor_regression fits margin coefficients
# for the matchup model, not these weights). History: Dean Oliver's 0.4069/0.4069/0.1432/0.0428 until
# 2026-02; 0.45/0.24/0.22/0.09 in compute_four_factor_index until 2026-03-17 (59f2840), then
# 0.47/0.24/0.21/0.08 via PipelineConfig while this constant still said 0.45/0.24/0.22/0.09.
# Consolidated 2026-11-13 (Task 7c.2) on 0.47/0.24/0.21/0.08 so team ffi_adj keeps its values.
FOUR_FACTOR_WEIGHTS = {
    'efg': 0.47,        # Effective FG% margin (most important)
    'tov': 0.24,        # Turnover edge
    'reb': 0.21,        # Rebounding edge
    'ftr': 0.08,        # Free throw rate margin
}

# Player ratings by season (ending year; season 2025 = 2024-25).
# ESPN play-by-play had no substitutions before 2024-25, so every NCAA stint from earlier seasons is a
# placeholder lineup and the RAPM part of MPR (bpr/obpr/dbpr), the on-court ratings and the lineup
# possessions built on those stints are not real. From NCAA_FIRST_PLAYER_SEASON up to the first
# substitution season the player API serves the box-score MPR (box_bpr/box_obpr/box_dbpr) in place of
# the RAPM blend and returns null for the lineup-derived fields. Serve-time only; nothing is written.
# Mirrors packages/core/src/config/ncaa.ts (NCAA_FIRST_PLAYER_SEASON, NCAA_FIRST_SUBSTITUTION_SEASON).
NCAA_FIRST_PLAYER_SEASON = 2020
NCAA_FIRST_SUBSTITUTION_SEASON = 2025


def is_box_mpr_season(year) -> bool:
    """True for a season whose served MPR is the box-score estimate (2020-2024)."""
    return year is not None and NCAA_FIRST_PLAYER_SEASON <= year < NCAA_FIRST_SUBSTITUTION_SEASON


def has_lineup_data(year) -> bool:
    """True from the first season with substitutions; before it the on_court_* fields are served as null."""
    return year is None or year >= NCAA_FIRST_SUBSTITUTION_SEASON
