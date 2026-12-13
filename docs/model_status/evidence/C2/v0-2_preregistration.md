# V0-2 pre-registration (written 2026-12-08, before any backtest run)

Bar (plan "Fast track", unchanged): beat CFBD Elo on margin MAE and Brier, overall and in at least 8 of 12
seasons; win-prob deciles within ±5 points of observed; report gap to closing line.
Spencer's ruling: 2020 reported separately and does not count toward the season count.

Interpretations fixed here:
- Season count: 2020 removed → at least 8 of the 11 seasons 2014–2019, 2021–2025, separately for MAE and for Brier.
- "Overall" = pooled over those 11 seasons (2020 shown alone and in a with-2020 line, not judged).
- Eval set: completed FBS-vs-FBS games with (regular season and CFBD week >= 10) or conference title game or
  postseason (bowls + CFP). spring_regular excluded.
- As-of: every eval game is predicted from a fit on games whose kickoff Eastern date is strictly before the
  game's Eastern date (same-day games never inform each other). HFA and the FCS level are fitted inside that
  same solve (cutoff games only). Prior = our own previous-season final rating (2013 from CFBD raw games,
  not stored).
- Elo benchmark: CFBD pregame Elo on each game row. Primary: Elo mapped to points in-fold
  (margin = a·Δelo + h·home, OLS on training seasons' eval games), win prob Φ(pred/σ), σ = training residual SD.
  Also shown: Elo's own logistic 1/(1+10^(-Δelo/400)) (Brier only). Judged against the primary.
- Model win prob: Φ(pred/σ), σ = SD of training-season eval residuals with the fold's chosen constants.
- Tuning: for held-out season S, the grid point minimizing pooled margin MAE over the other non-2020 seasons
  (2020 never in the tuning objective). Grid: cap C, prior weight λ (pseudo-games), prior regression κ,
  FCS shrink λ_fcs.
- Calibration: equal-count deciles of predicted P(home win), pooled over the 11 seasons; pass if every decile
  |mean predicted − observed| <= 5 points. Fixed-width bins also shown.
- Closing line: CFBD /lines; spread from "consensus" when present, else the median over providers;
  home margin = −spread; σ_line in-fold. Benchmark only.
