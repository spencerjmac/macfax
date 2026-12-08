"""
The strength-of-schedule formula (compute_sos and the schedule endpoint's remaining SOS):
the chance that an average D-I team wins a game against that opponent at that site.
A team's SOS is the mean over its games; lower is harder, rank 1 the hardest.
"""

import math


def baseline_win_prob(opp_adj_em, site_code: str, cfg) -> float:
    """site_code is 'H', 'A' or 'N' from the side of the team whose schedule it is; cfg is PipelineConfig."""
    site_adj = {"H": cfg.sos_home_advantage, "N": 0.0, "A": -cfg.sos_away_penalty}[site_code]
    diff = cfg.sos_baseline_adjem - (opp_adj_em or 0.0) + site_adj
    return 1.0 / (1.0 + math.exp(-diff / cfg.sos_logistic_sigma))
