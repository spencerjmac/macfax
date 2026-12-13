# NCAA Power 30 Ranking Model — Plan

**Status (Nov 28, 2026): planned, not started.**
- Target launch: Monday Jan 4, 2027 (start of conference play). Stretch goal: Dec 21.
- Launch happens only after the approval gate.
- Adapted from Spencer's CFP ranking model ("How JARVIS ranks teams", Nov 2026).
- Related docs:
  - Market plan: https://claude.ai/artifact/2NVAbqCJ16KGTksec1QBq3
  - Social pipeline: `claude/social-carousel-pipeline-plan.md`

## The claim the Power 30 makes

- **"How the selection committee would rank teams if the season ended today."**
- Résumé leads, and how good a team is carries real weight.
- Built only from MacFax data and models.
- Tested on the committee's own 1–68 seed lists.
- This claim can be checked against ground truth, which is what makes it defensible. An AP-style ranking has no ground truth to check against.

## Why JARVIS's two pillars fit college hoops

- The committee's team sheets already split the metrics into two groups:
  - **Results-based:** KPI, ESPN Strength of Record, Wins Above Bubble.
  - **Predictive:** BPI, KenPom, Torvik.
- JARVIS's Résumé and Power pillars map onto those two groups one for one.

## What carries over from JARVIS, and what changes

| JARVIS (CFB) | Power 30 (NCAA hoops) | Why |
|---|---|---|
| ESPN strength of record | **MacFax SOR:** the chance the 25th-best team (by MacFax AdjEM) would match this record against this schedule | Same definition the committee's SOR uses; no ESPN dependency |
| Wins above playoff benchmark | **MacFax WAB:** wins minus a bubble team's expected wins against the schedule | The committee's WAB uses the 45th-ranked NET team as the bubble. The 76-team field has 8 more at-large spots, so the benchmark moves deeper (Task 4) |
| Résumé SP+ (capped margin vs a top-five benchmark) | **Game-value résumé, KPI-style:** each game scored −1 to +1 from opponent quality, site and capped margin share, then averaged | KPI is the hoops résumé metric that uses margin |
| FPI + SP+ + adjusted EPA | **AdjEM with the MPR prior + AdjEM without it**, equal weight | The no-prior version plays EPA's role: no preseason contamination |
| External inputs | **None in production** | Data rights, and the ranking is MacFax's own. External ratings appear only as backtest baselines |
| Z-scores across 36 contenders | Z-scores across a **contender pool** (start: top 100 by either pillar; tested) | Z-scoring across 365 teams would compress the top |
| Fixed 60/40 | **Weights fit to the committee**, leave-one-year-out | JARVIS's own report card fit the CFP committee at 90–94% résumé, well off 60/40 |
| H2H if within 0.30 SD | H2H only when **one team won the season series**; split series ignored; threshold tested | Hoops teams often meet twice |
| QB injury adjustment | **v2:** a season-ending injury to a top player, valued with MPR | It can't be backtested yet, so it stays out of v1 |
| Last week = full rerun as of last week | Same, via as-of ratings (Task 2) | No estimated values needed; every input is in-house |

## Model spec (v1 starting configuration)

The starting values are JARVIS's, translated to hoops. The backtest decides what changes.

- **Résumé pillar.** A weighted average of z-scores:
  - SOR 35%
  - WAB 30%
  - Game-value résumé 35%
  - Candidate swap: a quadrant score (Q1 wins, Q3–Q4 losses) in place of the game-value résumé.
  - Quadrants use MacFax ratings in place of NET, with the NCAA's published site-based ranges.
- **Power pillar.** An equal average of:
  - AdjEM with the prior
  - AdjEM without the prior
- **Composite** = w × Résumé + (1 − w) × Power. Start with w = 0.60.
- **Head-to-head:**
  - Rule: if team A won the season series against B and their composites are within τ SD (start τ = 0.30), A goes directly ahead of B.
  - Applied in one pass, closest pairs first.
  - A team moves at most once per pass, so a cycle (A beat B, B beat C, C beat A) can't loop.
- **Early season:** the résumé weight ramps up with games played. The ramp is tested against a constant weight in experiment 6.
- **Multicollinearity:** average within each pillar first, then blend the pillars. Report the variance inflation factor (VIF) and the pillar correlation on every run. JARVIS reported 3.02 and 0.82.

## Ground truth

| Source | Seasons | Use |
|---|---|---|
| Committee overall seed lists, 1–68 | At least 2016–2026, no 2020: 10 tournaments. Check whether 2012–2015 exist | Primary target |
| Committee in-season top-16 reveal (mid-February) | 2017–2026: 10 reveals, 2020 included | In-season check |
| NET at Selection Sunday | 2019–2026 | Baseline |
| Bracket Matrix final consensus | As available | Benchmark for selection and seeding |

- **Never use DB seed columns as ground truth.** Prod has short tournament fields for 2014–2025, and several snapshots are missing seeds. Ground truth comes only from the official lists, stored as fixtures.
- **Assertions:**
  - 68 rows per season.
  - 16 rows per reveal.
  - Every team maps to a MacFax team ID.
  - Auto-bid flags present.

## Test protocol

**Evaluation sets**

- **Ordering:**
  - Take the committee's 68 teams, order them by the model, and compare with the committee's order.
  - Primary range: the top 40 seeds (the Power 30 plus a buffer).
  - Secondary range: all 68.
- **Selection:**
  - Hold that year's auto bids fixed.
  - Take the model's top N at-large teams, where N is that year's at-large count.
  - Compare with the committee's at-large set.
- **February:** the model as of the reveal date vs the committee's top 16.

**Metrics**

- Spearman rank correlation, on the top 40 and on all 68.
- Seed lines, where seed line = ceil(overall seed / 4):
  - mean absolute error in seed lines
  - exact-line rate
  - within-one-line rate
- At-large hits, plus last-four-in and first-four-out accuracy.
- February:
  - top-16 overlap
  - seed-line error
- Paymon-style score, for comparison with the Bracket Matrix:
  - 3 points per team correctly in the field
  - +2 for the exact seed
  - +1 for within one seed line
- Stability: median weekly absolute rank change in the top 30, from January on.

**Baselines the model must beat**

1. AdjEM alone.
2. The résumé pillar alone.
3. WAB alone.
4. JARVIS's fixed 60/40, translated (the starting configuration).
5. NET alone (2019 onward).

**Validation**

- Leave-one-year-out for every fitted parameter.
- Report per season and pooled.
- Report 2021 with and without (COVID-era schedules).

## Pass bar (fixed before any run)

- Beats baselines 1–3 on pooled top-40 Spearman and on seed-line error, and in at least 7 of 10 seasons.
- Ties or beats NET alone on 2019–2026. If it can't, the public claim becomes "matches NET", stated plainly.
- February top 16: beats AdjEM alone on both overlap and seed-line error.
- Stability stays within what Spencer approves after seeing the weekly report.
- **Simplicity rule:** a component or parameter stays only if it improves the pooled leave-one-year-out result by either:
  - at least 0.01 in top-40 Spearman, or
  - at least 0.05 lines in seed-line error.
  Otherwise it goes.
- At most about 5 fitted parameters in total:
  - résumé weight w
  - head-to-head threshold τ
  - pool size
  - margin cap
  - ramp length

## Experiments (one at a time, one report each, in this order)

1. Résumé weight w, grid 0.40–0.95.
2. Third résumé input: game-value résumé vs quadrant score.
3. Within-résumé weights: 35/30/35 vs equal vs WAB-heavy.
4. Head-to-head threshold τ: 0, 0.15, 0.30, 0.45.
5. Pool size: top 75, 100 or 150.
6. Early-season ramp vs constant weight, judged on the February check plus stability.
7. Margin cap in the game-value résumé.

## Gates

- The sequence: derive → backtest → report → Spencer approves → commit constants → production.
- No constants go into the DB before approval.

## Production (after approval)

- A new command, `compute_power_rankings --as-of <date>`, writes weekly rows with:
  - rank
  - composite
  - résumé rank
  - power rank
  - last week's rank
- Last week's rank comes from an as-of rerun of last week's date. It is never stored and then patched.
- Assert one row per team per date.
- Add an API endpoint for the social export.
- The Ranked List slides show résumé rank and power rank for every team, so every placement can be explained.
- Write a Methodology v1 entry and a Glossary entry with the measured backtest numbers. The public claim uses only measured numbers.

## Report card (public)

- **Weekly:** the biggest disagreements with the AP poll. This is the Monday hook.
- **February:** the Power 30 vs the committee's top-16 reveal.
- **Selection Sunday:** how the final Power 30 matched the committee's seed list.

## Tasks (one small Claude Code task each)

1. **Ground-truth fixtures.**
   - Contents: the committee's 1–68 seed lists (every season available) and the February top-16 reveals.
   - Columns: season, overall_seed, team_id, auto_bid, source_url.
   - Run the assertions above and report coverage.
2. **As-of ratings.**
   - Confirm `compute_adjusted_ratings` can run on games before a date, with and without the prior. If it can't, add `--as-of`.
   - Closure check: the Selection Sunday as-of run must reproduce the stored pre-tournament snapshot.
3. **Résumé calculators.**
   - SOR, WAB, the game-value résumé and the quadrant score, each as of a date, using that date's ratings.
   - Unit tests, plus a one-row-per-team-date assertion.
4. **Bubble benchmark.**
   - Find the MacFax AdjEM rank that matches the committee's last at-large teams, 2016–2026.
   - Then shift the benchmark for the 8 extra at-large spots in 2027.
   - Report; Spencer approves.
5. **Composite and head-to-head engine.** Pool z-scores, pillar averages, the blend and the head-to-head pass, with every parameter configurable.
6. **Backtest harness.** Leave-one-year-out, every metric and baseline above, one report table.
7. **Experiments 1–7,** each as its own task and report.
8. **Stability report.** Weekly as-of reruns for three seasons.
9. **Production command and API endpoint,** after approval.
10. **Methodology and Glossary entries** in `packages/core`.

## Watch-outs

- Calibrate on prod data. Local NCAA data differs from prod in 10 seasons.
- The pending prod NCAA data deploy recomputes ratings. If it lands mid-backtest, rerun from Task 6.
- Team ratings carry the MPR prior through a team's first 30 games. That's why AdjEM without the prior sits in the power pillar.
- The 2027 bubble moves. Re-derive the benchmark after Selection Sunday 2027 using the first 76-team list.
- The NCAA doesn't publish NET until December. A Power 30 that starts in late December or January is consistent with that.
- The player metric is MPR in public, never BPR.

---

## Rulings (appended 2026-11-29, from Task 7.2)

- **Amendment A approved Nov 29:** fitting and the pass bar use the NET era only (7 Selection Sundays + 8 February reveals, leave-one-season-out). The RPI era is reported for transparency.
- **Power weight = 0** (Task 7.1). Power 30 score = résumé pillar (+ H2H, τ pending experiment 4). Power rank is shown as information only.
- **Experiment 6** (early-season ramp) is judged on stability only; **experiment 8** runs only if a ramp is adopted.

## Rulings (appended 2026-11-29, from Task 7.3)

- **Exp 2:** keep (a) the current résumé (0.35 SOR, 0.30 WAB, 0.35 GV); no QS.
- **Pass bar for (a):** met on AdjEM (7/7), WAB (7/7), NET pooled SS line MAE (0.936 vs 1.057) and ρ (0.891 vs 0.856). Stability is pending.
- **Adoption rule for every step:** a change is adopted only if it beats the current config by ≥ 0.05 NET-era objective; ties keep the current config. Each step starts from the config adopted so far.

## Rulings (appended 2026-11-29, from Task 7.4)

- **7.3 adopted:** weights 0.35/0.30/0.35, τ = 0 (no H2H), P 100. **C = 25 is PROVISIONAL** (chosen in-sample, at the grid edge).
- **Claim and pass bar use held-out numbers only.**

## Rulings (appended 2026-11-30, from Task 10a)

- **v1 FINAL, constants approved:** résumé 0.35 SOR / 0.30 WAB / 0.35 GV; power weight 0; τ 0; P 100; C uncapped; SOR rank 25; GV rank 5; bubble 61 through 2026, 70 from 2027. No ramp.
- **QA flags approved** (alerts, not blocks):
  - median |Δrank| in the top 30 > 4 (Dec–Jan) or > 3 (Feb–Mar);
  - top-30 turnover > 8;
  - any move of 15+ into or out of the top 10.
- **D1 = (i):** no H2H adjustment; store the season series vs neighbouring teams for display.

## Rulings (appended 2026-12-01, from Task 10d)

- **Merge rule:** remove a worktree only after confirming main == branch head.
- **Public record** = overall record (all final games, including non-D-I), matching ESPN. Model inputs stay D-I only.

## Rulings (appended 2026-12-02, from Task 10g)

- **QA alerts** start the first Monday of December; earlier dates are informational only.
- **A game's date** = the US Eastern calendar date of tip-off.

## Rulings (appended 2026-12-02, from Task 7.5)

- **Game dates stay as stored** (NCAA US Eastern date of tip-off). 10g steps 1–4 dropped.
- **Reveal as-of** = the committee's stated data cutoff for that reveal, else the day before the reveal. The reveal airs Saturday ~12:30 PM ET, so the old as-of (reveal date) leaked Saturday games.

> **Note (2026-12-02, found during Task 7.5): the premise of the date ruling is wrong for most seasons.** Only
> 2025-26 and 2026-27 (NCAA feed) store the US Eastern date. Every ESPN-sourced row (through 2024-25) stores the
> UTC date of tip-off, so most night games are dated one day late. Awaiting a new ruling.
>
> **Task 7.5 outcome:** the pre-registered rule fired. With data-cutoff reveal inputs, the 2022 fold picks C 40
> instead of uncapped (also with Eastern dates in a throwaway copy). No updated numbers adopted.

## Rulings (appended 2026-12-03, from Task 10h)

- **Amendment B (Dec 2):** inside a fold, candidates within 0.05 of the best are tied; ties break toward fewer
  parameters (uncapped beats a cap). Quote the as-run nested numbers (objective 0.618), not in-sample.
- **Game date** = US Eastern date of tip-off, all seasons. History through 2024-25 is stored as UTC; repair it.
- **Check every season, not a sample,** before any claim about the data.

> **Task 10h outcome (2026-12-03):** local game dates repaired (main dc0ff42, 73,276 rows, 2005-2025). The Task 7.5
> select rerun on the repaired DB reproduces run_et_scratch exactly. Under Amendment B, C stays uncapped; quote
> nested held-out objective 0.618. Prod not yet repaired.

## Rulings (appended 2026-12-03, from Task 10i)

- **Weekly rankings:** as of Sunday with `--late-games-until 06:00`, labelled "through <Sunday>".
- **QA alerts** apply to as-of dates on/after Dec 1; earlier runs record QA as informational.
  (Replaces the "first Monday of December" start from 10g.)
- **Write floor:** no write task below 10 GB free.

> **Task 10i outcome (2026-12-03, local only, main 6bdec87):** 11-02 Detroit Mercy exhibition removed
> (data_fixes/2026-12-03_detroit_mercy_exhibition.py; ingest never stores 6653175). Two JWU (Providence) games
> ingested as non-D-I. Stored 2027 runs are now 11-22 and 11-29 (both late-games-until 06:00). QA before Dec 1 is
> informational. /api/games/ orders ties by id. Prod has none of the data changes.
