# Our 2025-26 ratings vs the KenPom table (rating level, not game prediction)

MS-2b, 2026-12-12. Source: `~/Workspace/macfax-runs/kenpom/kenpom_2026.txt` (a pasted KenPom 2025-26 ratings table, 365 teams, file dated 2026-11-24, season-final including tournament results). The table is **not** copied into the repo (KenPom terms are unchecked; plan decision D4: benchmark only, stored privately). Team match: `backend/mappings/kenpom_team_names.yml`, 365 of 365 matched. Ours: local `TeamSeasonRatings`, season 2026, final rows (not pre-tournament), computed 2026-11-24.

| Comparison (365 teams) | Result |
|---|---|
| Spearman, KenPom NetRtg vs our AdjEM | 0.995 (Pearson 0.996) |
| Mean difference (ours − KenPom), SD, MAE | +0.05, 1.66, 1.40 points |
| Mean rating | KenPom 0.00, ours 0.05 |
| Top-25 overlap / top-50 overlap | 23 / 50 |
| Spearman, offense and defense | ORtg 0.994, DRtg 0.993 |

What it shows: our AdjEM tracks KenPom's final ratings closely. What it does not show: accuracy. It is one season, ratings after the games they describe, with no game-level predictions. It holds up no status.
