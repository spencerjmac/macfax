# DATA-EP: first-and-10 at yards-to-goal 75 (C5, data-shape check)

Branch `audit/cfb-ep-data` off main `7994cab`. Local DB read-only, no model fits, no CFBD calls. 2014-2026, all `play_based_games`,
CR-4a row rules and labels (`cfb.ep`) unchanged. Scripts and JSON sit beside this file: `data_ep_75.py/.json` (breakdowns, automated
label and offense checks, hand-check sample), `data_ep_75_selection.py/.json` (team-strength check), `data_ep_75_rows.py/.json`
(unnamed kneels, kickoff texts), `data_ep_75_handcheck.txt` (the 40 hand-checked plays with context).

## Verdict

**Real football effect, not a data or label defect.** Two separate things, both explained:

1. **The 13x play count is a rule, not a data artefact.** A kickoff touchback is spotted at the 25, which is yards-to-goal 75. Of the
   66,561 drive-opening 1st & 10 plays at 75, 60,893 (91.5%) follow a Kickoff row (42,271 touchbacks, 11,920 start-of-half kickoffs, 1,477 fair
   catches, 2,264 returns, 3,683 whose text names no result); 74 and 76 are returns and punts ending one yard away.
2. **The low next-score value (+0.29 vs +1.0) is team-quality selection.** The drive after a touchback follows a score by the *other*
   team: the receiver is the weaker side. A punt drive follows a stop of the *other* team: the receiver is the stronger side. Matched on
   the two teams' margins in their earlier games, the gap shrinks from 0.46 to 0.13 (below, on the openers that have a strength figure). Like-for-like start types agree at 75 and 74/76.

No label is wrong: the next-score label re-derived from the running score columns matches the stored label on **all** 66,561 openers at 75,
5,015 at 74 and 4,833 at 76 (0 differences). 40 of 40 hand-checked plays are right. No kickoff, timeout, end-of-period,
coin-toss or kneel rows sit in the EP rows at 75.

## 1. The gap, broken down (drive-opening 1st & 10 plays; "opening" = first EP row of its drive; value = observed next-score value, offense's view)

Totals: 75 openers 66,561, mean +0.290; 74/76 openers 9,848, mean +1.015.
Non-openers: 75 2,162 at +1.26; 74/76 3,536 at +1.03
(so the whole gap is in the openers).

### By season (no era effect: 75 is below 74/76 in every season; 2020 is the only near-tie)

| season | 75 openers n | mean | 74/76 openers n | mean |
|---|---|---|---|---|
| 2014 | 3,884 | +0.20 | 932 | +0.88 |
| 2015 | 4,195 | +0.36 | 915 | +0.93 |
| 2016 | 4,103 | +0.29 | 942 | +0.96 |
| 2017 | 4,356 | +0.36 | 886 | +0.84 |
| 2018 | 5,549 | +0.28 | 832 | +1.22 |
| 2019 | 5,580 | +0.31 | 858 | +1.16 |
| 2020 | 3,471 | +0.59 | 508 | +0.61 |
| 2021 | 5,394 | +0.30 | 677 | +1.24 |
| 2022 | 5,250 | +0.16 | 668 | +0.68 |
| 2023 | 5,715 | +0.19 | 702 | +1.25 |
| 2024 | 5,960 | +0.27 | 669 | +0.86 |
| 2025 | 6,592 | +0.34 | 651 | +1.19 |
| 2026 | 6,512 | +0.23 | 608 | +1.38 |

### By how the drive started (previous substantive row, skipping timeouts and end-of-period rows)

| start type | 75 n | 75 mean | 74/76 n | 74/76 mean |
|---|---|---|---|---|
| kickoff: touchback | 42,271 | +0.18 | 5 | -1.40 |
| kickoff: start of half | 11,920 | +0.57 | 465 | +1.49 |
| kickoff: other (no result in text) | 3,683 | +0.12 | 207 | +0.27 |
| punt | 2,665 | +1.10 | 3,843 | +1.36 |
| kickoff: return | 2,264 | +0.62 | 3,667 | +0.65 |
| turnover / downs / other change of possession | 1,573 | -0.38 | 953 | +0.85 |
| kickoff: fair catch | 1,477 | +0.37 | 43 | +0.91 |
| missed field goal | 365 | +0.87 | 613 | +1.22 |
| same offense as the prior row | 240 | -0.76 | 42 | +1.14 |
| game start (no prior row) | 103 | +1.11 | 10 | -1.40 |

- Where both exist the two spots agree: kickoff return **+0.62 vs +0.65** (2,264 vs 3,667 plays), punt +1.10 vs +1.36, missed field goal +0.87 vs +1.22.
- 91% of the 75 openers are kickoff touchback / start-of-half / no-result kickoffs, which barely exist at 74/76. 74/76 is mostly punts and returns.
- Standardising the 75 start-type means to the 74/76 start-type mix gives **+0.71** against the actual +1.01
  (kickoff touchbacks and no-result kickoffs have almost no 74/76 counterpart, so this mix is thin; read it with the by-type rows above).
- Kickoff touchbacks at 75 split by what came before the kickoff: after a scoring row 41,324 at +0.19; not after a score
  947 at -0.29 (start-of-half kickoffs are their own row above: +0.57).

### By time left in the half

| time left in half | 75 n | 75 mean | 74/76 n | 74/76 mean |
|---|---|---|---|---|
| 0-119s | 5,202 | +0.32 | 853 | +0.52 |
| 120-299s | 5,220 | +0.57 | 883 | +0.94 |
| 300-599s | 8,824 | +0.53 | 1,414 | +1.11 |
| 600-899s | 9,427 | +0.26 | 1,589 | +0.96 |
| 900-1199s | 9,666 | +0.15 | 1,515 | +0.98 |
| 1200-1499s | 9,508 | +0.02 | 1,503 | +0.98 |
| 1500-1800s | 18,714 | +0.32 | 2,091 | +1.27 |

Touchback vs punt at the same time left (touchback openers are 64% of all 75 openers; the pattern is the same in every bucket: touchbacks below punts, except the last 2 minutes):

| time left | touchback@75 n | mean | punt@75 n | mean | punt@74/76 n | mean |
|---|---|---|---|---|---|---|
| 0-119s | 3,824 | +0.40 | 216 | +0.36 | 285 | +0.79 |
| 120-299s | 4,021 | +0.58 | 265 | +1.00 | 346 | +1.29 |
| 300-599s | 6,876 | +0.49 | 400 | +1.47 | 603 | +1.31 |
| 600-899s | 7,459 | +0.12 | 417 | +1.63 | 665 | +1.13 |
| 900-1199s | 7,520 | +0.17 | 443 | +0.91 | 618 | +1.69 |
| 1200-1499s | 7,527 | -0.09 | 467 | +1.22 | 633 | +1.36 |
| 1500-1800s | 5,044 | -0.24 | 457 | +0.79 | 693 | +1.61 |

Touchbacks are lowest early in the half (first 5 to 10 minutes: -0.24, -0.09). That is the signature of selection: a team that scores in the first
minutes of a half is usually the stronger one, and the other side is receiving.

### By stored source

| source | 75 openers n | mean | 74/76 openers n | mean | 75 touchbacks n | mean | 74/76 punts n | mean |
|---|---|---|---|---|---|---|---|---|
| cfbd | 62,898 | +0.29 | 9,304 | +1.03 | 40,022 | +0.17 | 3,627 | +1.37 |
| espn | 3,663 | +0.35 | 544 | +0.83 | 2,249 | +0.34 | 216 | +1.30 |

Both sources show the gap (cfbd +0.29 vs +1.03; espn +0.35 vs +0.83). ESPN-stored games are 5.5% of the openers. No source defect.

## 2. Hand check and automated checks

**Hand check (seeded, `data_ep_75_handcheck.txt`): 40 plays, 40 correct.** 10 each at 75 from 2014-17, 2018-22, 2023-26 and 10 at 74/76 across all years
(37 cfbd, 3 espn; each play's source is in the file). For each play the file shows the 3 rows before it, the
play, the next 2 rows and the next scoring row in the half. In all 40: the opening play's offense is the receiving team (the kickoff row names the kicking team, the next row
the receiver); the drive id is the receiver's drive; and the stored next-score label is the first score after the play in that half (including "none" when the half ends first, plays #25, #26, #37 and #38).
Examples: #01 Texas Tech receives after TCU's TD, half is 52-55 in the last 20 seconds, none; #05 Colorado State after Colorado's FG, Colorado's TD next, opp_td;
#19 Michigan State's first play is a 75-yard TD, td.

**Automated checks over every opener:**

| check | 74 | 75 | 76 |
|---|---|---|---|
| openers | 5,015 | 66,561 | 4,833 |
| label recomputed from the running score columns differs from stored label | 0 | 0 | 0 |
| play offense differs from the drive's offense | 6 | 74 | 11 |
| after a Kickoff row, opener's offense equals the kickoff row's offense (the kicker) | 7 of 1,729 | 54 of 60,893 | 2 of 1,566 |

The recompute uses only `home_score`/`away_score` deltas, the game's home team and the row's offense, so it does not share code with `ep.next_score_classes`.
Offense mismatches are 0.1% at 75 (74 plays; 0.11%); the 54 kicker-offense rows are unexplained (cause not investigated). Together about 0.2% of the 75 openers: moving
the 75 mean by at most about 0.01. Not material; not the cause.

## 3. Rows at 75 that are not real scrimmage plays

All rows at 1st & 10, ytg 75, periods 1-4: 70,514. Excluded by the EP rules: non_play 1,411, kneel 369, kickoff 11. The 68,723 EP rows left:

- Text matches inside EP rows at 75: kickoff 0, touchback 0, timeout 0, end of period/half/game 0, kneel 0, spike 0, coin toss 0, field goal 0. Three rows are typed `Punt` (3 of 68,723; immaterial). Two-point 15 and extra point 119 are touchdown plays whose own text names the try ("(Connor Coles PAT BLOCKED)"), i.e. real scrimmage plays.
- **Penalty-typed rows: 3,341 (4.9%), of which 3,177 are openers.** Same share as at the neighbours (opening share of Penalty-typed rows by yards-to-goal: 70: 4.4%, 73: 3.9%, 74: 4.5%, **75: 4.8%**, 76: 4.2%, 77: 4.2%). Only 14 of the 3,177 are followed by another 1st & 10 at 75 in the same drive (a possible duplicate state). Their mean value is -0.11. Not a defect.
- "no play" in the text: 1,607 of 68,723 at 75 (2.3%); 178 of 7,036 at 74 (2.5%); 140 of 6,348 at 76 (2.2%). Same.
- Unnamed kneels (Rush, last 60 s of period 2 or 4, gain 0 or negative by text, no kneel word): 595 of 68,723 at 75 (0.87%); 148 of 13,384 at 74/76 (1.1%); 1,769 of 205,744 at other yard lines 60-90 (0.86%). No excess at 75.
- Kickoff-started openers with no result word in the kickoff text: 3,683 ("<kicker> kickoff for 53 yds", no touchback or return mentioned; 3,401 cfbd, 282 espn). The text does not say how they ended; they are 5.5% of the openers
  and their value (+0.12) is just as low, consistent with the after-score selection below.

## 4. Why the value is low: selection by team quality

Next-score mix for drive openers at 75 vs 74/76 (offense's view): after kickoff touchback td 31.5%, opp_td 29.9%, none 17.7%;
after punt at 75 td 37.5%, opp_td 23.9%; at 74/76 td 37.4%, opp_td 24.7%.
After a touchback the receiver and the team that just scored are close to even for the next touchdown; after a punt the receiver is ahead about 1.6 to 1.

Team-strength check (`data_ep_75_selection.py`): d = receiving team's mean margin in its earlier games that season minus the other team's (both need 3 earlier games; 42,921 openers at 75).

| group | n | mean d | mean value |
|---|---|---|---|
| kickoff after score | 32,695 | -3.8 | +0.55 |
| start of half | 8,419 | -0.8 | +0.79 |
| punt | 1,807 | +1.9 | +1.01 |

The receiver after a score is 3.8 points weaker per game than the scorer; after a punt it is 1.9 points stronger. By d bin (n, mean value):

| d | after score n | mean | start of half n | mean | punt n | mean |
|---|---|---|---|---|---|---|
| <-14 | 8,254 | -0.77 | 1,691 | -1.09 | 290 | -0.39 |
| -14..-7 | 5,113 | +0.09 | 1,168 | -0.35 | 219 | -0.59 |
| -7..-3 | 3,327 | +0.50 | 839 | +0.67 | 181 | +0.62 |
| -3..3 | 5,182 | +0.75 | 1,356 | +0.68 | 276 | +0.84 |
| 3..7 | 2,947 | +1.27 | 788 | +1.46 | 173 | +1.42 |
| 7..14 | 3,678 | +1.60 | 1,095 | +1.93 | 263 | +1.77 |
| >14 | 4,194 | +2.09 | 1,482 | +2.79 | 405 | +2.50 |

Value rises with d in every group. Weighted to the punt group's d distribution, the after-score kickoff mean is **+0.88** and the start-of-half mean **+1.00**, against the punt mean +1.01.
After-score kickoffs in the first 5 minutes of a half: +0.23 at mean d -4.5, vs start-of-half +0.79 at d -0.8.
What is left (about 0.13 after standardising) is within noise of a crude proxy; the in-game part of the signal (the team that just scored is hot) is not removed.

## Consequences for C5

- CR-4a-3's 75 spike is not a data defect; nothing to fix in the rows or labels, and no rebuild is needed.
- The spike is a **state feature the EP models cannot see**: yards-to-goal 75 mixes after-score touchbacks (weak receiver) with punts and returns (neutral or strong receiver). A model of down, distance, yards-to-goal and time cannot separate them, so M4 carves a 0.67 cliff and M3 smooths it.
- Options for a ruling, in the order I would try them (no fits done here):
  1. **Drive-start feature** known at the snap: after-score kickoff / start-of-half kickoff / punt / turnover. The 75 split above (after-score +0.19, start-of-half +0.57, punt +1.10) is the size of the effect.
  2. **Pre-snap team strength** (the L1 v1 as-of ratings, already leak-free) as a feature. This is what the d-bin table is a crude version of.
  3. Neither: EP is the league-average value of a state, so the spike is the right answer for "average team at this state"; then the smoothness check should exclude yards-to-goal 75 (the earlier ruling option) and the closure check should be read by start type.
- Drive-clustered closure (CR-4a-3) is unaffected.
