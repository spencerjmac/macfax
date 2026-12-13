"""
Serve-time rules for NCAA player ratings in seasons whose lineups are placeholders (ncaa/constants.py).

ESPN play-by-play had no substitutions before 2024-25, so for those seasons:

  * every on_court_* field is null (all seasons before 2025);
  * for 2020-2024 (is_box_mpr_season) MPR / O-MPR / D-MPR are the box-score estimates (box_bpr / box_obpr /
    box_dbpr) in place of the RAPM blend, with source "box_bpr", and the other lineup-derived fields
    (off_poss, def_poss, the MPIR trio, the on-court team adjustments, wins_added), the Four Factor
    Impact fields (FFII and the eight impact components and four margins, all RAPM) and the RAPM fit
    internals (baseline_*, prior_*) are null;
  * a player with no box estimate has no MPR (null), never the RAPM value.

Nothing is written to the database: the stored bpr/obpr/dbpr stay as they are.
"""
from ncaa.constants import has_lineup_data, is_box_mpr_season

BOX_SOURCE = "box_bpr"

# Lineup-derived fields besides on_court_* that a box-MPR season serves as null
LINEUP_ONLY_FIELDS = (
    "off_poss", "def_poss", "o_mpir", "d_mpir", "mpir",
    "adj_team_off_eff_on", "adj_team_def_eff_on",
    "wins_added",  # built from the RAPM-blend MPR and minutes, so not a box-score number
)

# Four Factor Impact: RAPM-based (player-specific), so built on the placeholder lineups too
FACTOR_IMPACT_FIELDS = (
    "four_factor_impact_index",
    "off_efg_impact", "def_efg_impact", "off_tov_impact", "def_tov_impact",
    "off_orb_impact", "def_reb_impact", "off_ftr_impact", "def_ftr_impact",
    "efg_impact_margin", "tov_impact_margin", "reb_impact_margin", "ftr_impact_margin",
)

# RAPM fit internals: the baseline RAPM estimate and the prior the fit started from
RAPM_FIT_FIELDS = (
    "baseline_obpr", "baseline_dbpr",
    "prior_mean_obpr", "prior_mean_dbpr", "prior_sd_obpr", "prior_sd_dbpr",
)

MARKET_VALUE_UNAVAILABLE_REASON = (
    "Market value is derived from the lineup-based (RAPM) MPR, and lineup data isn't available before 2024-25."
)

# Served MPR field -> the stored box field it reads in a box-MPR season
BOX_MPR_FIELDS = {"bpr": "box_bpr", "obpr": "box_obpr", "dbpr": "box_dbpr"}


def served_mpr_field(field: str, season_year) -> str:
    """The stored column an MPR field is read from in this season (for ordering and filtering)."""
    return BOX_MPR_FIELDS.get(field, field) if is_box_mpr_season(season_year) else field


def serve_pre_lineup_mpr(data: dict, season_year) -> dict:
    """Apply the rules above to one serialized PlayerSeasonStats row."""
    if has_lineup_data(season_year):
        return data
    for key in data:
        if key.startswith("on_court_"):
            data[key] = None
    if is_box_mpr_season(season_year):
        for served, stored in BOX_MPR_FIELDS.items():
            data[served] = data.get(stored)
        for key in ("bpr_source", "obpr_source", "dbpr_source"):  # the stored value for box rows is "box_bpr" on all three
            data[key] = BOX_SOURCE if data.get(f"box_{key.split('_')[0]}") is not None else None
        for key in LINEUP_ONLY_FIELDS + FACTOR_IMPACT_FIELDS + RAPM_FIT_FIELDS:
            if key in data:
                data[key] = None
    return data
