# S5: NBA MPR vs RAPTOR / LEBRON on next-season stints, NBA Wins Added closure

2026-12-15, branch audit/scorecard, `manage.py scorecard_s5` at cf73427. Local DB read-only. Card statuses are
unchanged; these are inputs for Spencer's rulings.

Evidence:

- `evidence/B3/S5_mpr_stints_*` (MPR on stints)
- `evidence/B4/S5_wadd_closure_*` (Wins Added closure)

External data:

- **538 RAPTOR / PREDATOR / WAR:** GitHub fivethirtyeight/data `nba-raptor/`, CC BY 4.0. Raw files are in
  `~/Workspace/macfax-runs/scorecard-s5/538`, outside git. The GitHub files end with 2021-22; 2022-23 is only on
  projects.fivethirtyeight.com and was not fetched.
- **LEBRON:** the local `data/nba/lebron-data-2016…2026.csv`.
- **DARKO: skipped.** darko.app's home and About pages state no terms of use or licence for its CSV downloads. They
  say only that downloads exist, so the S5 condition (stated terms allowing private benchmarking) is not met.

## (1) MPR on next-season stints (B3)

Method:

- **Scorer:** the existing scorer, `nba.analytics.eval_stints` (a sparse copy that reproduces `score()` exactly).
  Season Y's ratings score season Y+1's stints. The intercept and HCA are refit per candidate; unrated players
  count as 0.
- **Same players and stints:** each candidate keeps only the players every source in the panel rates for Y.
- **Player ids:** joined on NBA person id. RAPTOR's Basketball-Reference ids were mapped by name within season and
  franchise: 1,838 ids, no conflicts, ≥ 99.5% of RAPTOR possessions every season. The 9 matches where the names
  differ were checked by hand and are the same person.
- **Reading the numbers:** gain = MSE with all ratings 0 minus the candidate's MSE (higher is better). Δ = MPR minus
  the other source (negative: MPR better). Pooled figures exclude the partial 2026 → 2027 target.

| Panel (sources) | MPR gain | Other gains | MPR − other, Δ MSE (block SE), seasons MPR better |
|---|---|---|---|
| RAPTOR, 2006–2022, 20,317 games | 31.34 | RAPTOR 23.16, PREDATOR 23.12 | RAPTOR −8.19 (1.57) 17/17; PREDATOR −8.22 (1.32) 16/17 |
| LEBRON, 2016–2025 | 30.34 | LEBRON 25.10 | −5.24 (0.54) 10/10 |
| All four, 2016–2022 | 29.24 | LEBRON 24.22, RAPTOR 22.93, PREDATOR 20.89 | LEBRON −5.02 (0.75), RAPTOR −6.31 (1.53), PREDATOR −8.35 (0.87); 7/7 each |

- **MPR predicts next-season stints better than RAPTOR, PREDATOR and LEBRON, in every season of every panel**
  (one exception: PREDATOR in 2013 → 2014, +0.11). Game SEs are 0.6–0.9, so every pooled gap is more than 3 block
  SEs.
- **Scale does not explain it.**
  - The scorer fits no slope. Slopes the ratings would need on these stints: MPR 0.92, RAPTOR 0.75, PREDATOR 0.74,
    LEBRON 1.26. RAPTOR is too wide; LEBRON is too narrow.
  - With a leave-one-season-out slope per source, the gaps shrink but stay: RAPTOR −5.62 (1.04), PREDATOR −5.40
    (0.89), LEBRON −4.19 (0.55).
- **Low-minute players explain part of the RAPTOR gap.** RAPTOR rates every player, including very short stints.
  Restricting the rated set to players with ≥ 500 minutes in Y:
  - RAPTOR gap −8.19 → −3.26 (0.82), MPR better in 15/17 seasons.
  - PREDATOR −4.76 (0.78).
  - LEBRON (2016–2022) −4.41 (0.51), 7/7.
- **PREDATOR**, 538's "predictive" version, is no better than RAPTOR here.
- **Partial 2026 → 2027** (236 games): MPR − LEBRON −3.03 (game SE 4.45). Too few games to read.

**Development seasons vs held-out seasons.** The native-1 recipe was chosen on this same metric. The Phase 2–4
scorecard (`evidence/B3/t44_scorecard.md`) shows the 2017–2025 seasons. Sources 2006–2015 were held out from every
development decision (pre-registration doc 06).

The split below is computed from the per-season Δs in the summary JSON. Each is possession-weighted (the pooled
formula); the block SE treats seasons as clusters.

| MPR minus | Sources 2006–2015 (held out) | Sources 2016–2022 (development era) |
|---|---|---|
| RAPTOR | −4.61 (1.36), 10/10 | −12.98 (2.14), 7/7 |
| PREDATOR | −5.44 (1.44), 9/10 | −11.94 (1.60), 7/7 |
| RAPTOR, ≥ 500 min | −2.00 (0.84), 8/10 | −4.94 (1.37), 7/7 |
| RAPTOR, calibrated | −3.76 (1.03), 9/10 | −8.11 (1.65), 7/7 |

- **On held-out seasons MPR still leads**, by about half as much.
- **The development-era gap is larger.** Selection on these targets is one reason. The other is that 2014+ RAPTOR is
  a different model (player tracking) from 2001–2013 RAPTOR (box plus single-year plus-minus). This run cannot
  separate the two.
- **Every LEBRON season falls in the development era.** No held-out LEBRON comparison is possible (LEBRON starts in
  2016).

**Bias toward MPR that this test cannot remove.** MPR is fitted on our own stints: the same play-by-play parser,
possession counts and lineup reconstruction as the targets. RAPTOR and LEBRON come from other play-by-play
processing. Any parser quirk that persists from season Y to Y+1 helps MPR only. The size of that effect is unknown.

## (2) Wins Added closure (B4)

Method:

- **x (W.Add):** team Σ stored wins_added; each traded player is split by regular-season seconds.
- **Targets:** actual wins and schedule-adjusted wins (wins minus an average team's expected wins on the same
  schedule), both per 82 games.
- **Fit:** OLS per season and pooled within season. All metrics are in-sample: end-of-season values vs the same
  season.

| x (pooled within season) | Team-seasons | r vs wins | Slope | RMSE | r vs schedule-adjusted |
|---|---|---|---|---|---|
| W.Add 2006–2026 | 630 | 0.918 | 0.74 | 4.91 | 0.915 (slope 0.71) |
| Adjusted Net (reference) | 630 | 0.966 | — | 3.20 | 0.965 |
| W.Add 2006–2022 | 510 | 0.914 | 0.74 | 5.03 | 0.910 |
| RAPTOR WAR 2006–2022 | 510 | 0.965 | 1.00 | 3.26 | 0.964 (slope 0.98) |

- **Team W.Add tracks wins (r 0.92) but less closely than team Adjusted Net (0.97).**
- **RAPTOR WAR closes better on every season**: higher r and lower RMSE in 17/17 seasons, on both targets.
- **Scale: one W.Add is about 0.74 actual wins.**
  - Per-season slopes are 0.63–0.80, except 2020 (0.97).
  - Team W.Add's spread is 1.24× the spread of wins (r ÷ slope). The reverse fit (W.Add on wins) has slope 1.14.
  - RAPTOR WAR's slope is 1.00 with spread 0.97× that of wins, so noise in x alone does not explain W.Add's
    slope below 1.
  - This does not contradict the 2026-11-26 divisor gate. That gate calibrated W.Add against wins implied by
    Adjusted Net (G·(k/4)·adj_net), not against actual wins.
- **Level:** the league sums to about 850 W.Add a season (28.3 a team). The fitted intercept puts a zero-W.Add team
  at about 20 wins per 82.
- **The schedule adjustment changes almost nothing** (r drops by about 0.003). NBA schedules are close to balanced.
- **2027 so far** (partial season): r 0.746.

## Caveats

- Local DB, not prod. Local MPR is native-1 as recomputed 2026-11-18/28. Prod's MPR was not read and can differ.
- **RAPTOR versions:** 2006–2013 RAPTOR is the box plus single-year plus-minus version; 2014+ is full RAPTOR. Both
  are 538's final end-of-season values.
- **Projection rules:** all three sources are end-of-season ratings for Y used as-is. No aging or regression rule
  was applied to any of them.
- **No 2022-23 RAPTOR:** it is off GitHub and was not fetched.
- **Not tested here:** EPM (no download checked) and DARKO (skipped, no stated terms).
