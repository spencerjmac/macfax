// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  basisText, checksToList, headlineText, impactPool, killShotText, luckText, markerPercent, opponentText,
  recentGames, scoreDash, topByMpr,
} from '../components/team/overview.ts';
import { BOX_MPR_NOTE, isBoxMprSeason } from '../../../packages/core/src/config/ncaa.ts';

let n = 0;
const g = (o) => ({
  id: ++n, game_id: n, game_date: '2026-11-01', opponent_name: 'X', opponent_rank: 50, home_away: 'H',
  result: 'W', margin: 4, pts: 78, went_to_ot: false, ...o,
});

test('recent games: played only, newest first, last game plus the 9 before it', () => {
  const log = [];
  for (let d = 1; d <= 12; d++) log.push(g({ game_date: `2026-11-${String(d).padStart(2, '0')}`, opponent_name: `T${d}` }));
  log.push(g({ game_date: '2026-11-20', result: null, opponent_name: 'unplayed' }));
  log.push(g({ game_date: '2026-11-21', result: '-', opponent_name: 'canceled' }));
  const { last, previous } = recentGames(log);
  assert.equal(last.opponent_name, 'T12');
  assert.equal(previous.length, 9);
  assert.equal(previous[0].opponent_name, 'T11');
  assert.equal(previous[8].opponent_name, 'T3');
});

test('recent games: fewer than 10 played, none played', () => {
  assert.equal(recentGames([g({}), g({})]).previous.length, 1);
  assert.deepEqual(recentGames([g({ result: null })]), { last: null, previous: [] });
});

test('headline: "W 78–74 vs USC (N)", en dash, OT, at / vs', () => {
  const usc = g({ opponent_name: 'USC', home_away: 'N', pts: 78, margin: 4 });
  assert.equal(headlineText(usc), 'W 78–74 vs USC (N)');
  assert.equal(headlineText(g({ opponent_name: 'Duke', home_away: 'A', result: 'L', pts: 61, margin: -9, went_to_ot: true })), 'L 61–70 OT at Duke');
  assert.equal(opponentText(g({ opponent_name: 'Duke', home_away: 'H' })), 'vs Duke');
  assert.equal(scoreDash({ pts: 70, margin: null }), '70');
});

test('marker position from a percentile, null when missing', () => {
  assert.equal(markerPercent(1), 100);
  assert.equal(markerPercent(0.5), 50);
  assert.equal(markerPercent(0.1234), 12.3);
  assert.equal(markerPercent(2), 100);
  assert.equal(markerPercent(null), null);
  assert.equal(markerPercent(NaN), null);
});

test('kill shot margin and luck: signed, "—" when null', () => {
  assert.equal(killShotText(1), '+1.00');
  assert.equal(killShotText(-0.375), '-0.38');
  assert.equal(killShotText(0), '0.00');
  assert.equal(killShotText(null), '—');
  assert.equal(luckText(1.24), '+1.2');
  assert.equal(luckText(-0.04), '0.0');
  assert.equal(luckText(undefined), '—');
});

const p = (o) => ({ player_id: String(++n), player_name: 'P' + n, gp: 10, mpg: 20, bpr: 1, obpr: 0.5, dbpr: 0.5, bpr_source: 'rapm', ...o });

test('top players: the Impact default pool (minutes floor, lineup-rated), best MPR first, at most 8', () => {
  const players = [
    ...Array.from({ length: 10 }, (_, i) => p({ bpr: i })),
    p({ bpr: 99, bpr_source: 'box' }),        // box estimate: not in the default Impact view
    p({ bpr: 98, mpg: 1 }),                    // under the minutes floor
    p({ bpr: null }),
  ];
  const pool = impactPool(players, 50, false);
  assert.equal(pool.length, 10);
  const top = topByMpr(pool);
  assert.equal(top.length, 8);
  assert.deepEqual(top.map((x) => x.bpr), [9, 8, 7, 6, 5, 4, 3, 2]);
  assert.deepEqual(impactPool(players, 50, true), []);
});

test('top players in a box-MPR season: every player over the floor with an MPR, source ignored', () => {
  const players = [p({ bpr: 3, bpr_source: 'box_bpr' }), p({ bpr: 2, bpr_source: 'rapm' }), p({ bpr: 9, mpg: 1 }), p({ bpr: null })];
  assert.deepEqual(impactPool(players, 50, false, true).map((x) => x.bpr), [3, 2]);
  assert.deepEqual(impactPool(players, 50, false, false).map((x) => x.bpr), [2]);
  assert.deepEqual(impactPool(players, 50, true, true), []);
});

test('box MPR seasons are 2020-2024, with the exact note', () => {
  assert.deepEqual([2015, 2019, 2020, 2022, 2024, 2025, 2026, 2027].map(isBoxMprSeason), [false, false, true, true, true, false, false, false]);
  assert.equal(isBoxMprSeason(undefined), false);
  assert.equal(BOX_MPR_NOTE, "box-score estimate; lineup data isn't available before 2024-25.");
});

test('crystal ball compact lists failed and inactive checks only', () => {
  const items = [
    { key: 'a', label: 'A', passed: true, active: true, valueDisplay: '1', thresholdDisplay: '1' },
    { key: 'b', label: 'B', passed: false, active: true, valueDisplay: '1', thresholdDisplay: '2' },
    { key: 'c', label: 'C', passed: false, active: false, valueDisplay: '', thresholdDisplay: '', inactiveReason: 'no data' },
  ];
  const { failed, inactive } = checksToList(items);
  assert.deepEqual(failed.map((c) => c.key), ['b']);
  assert.deepEqual(inactive.map((c) => c.key), ['c']);
  assert.equal(basisText('live'), 'current profile');
  assert.equal(basisText('selection_sunday'), 'Selection Sunday profile');
});

// ── League-relative heat (leagueHeat.ts) ─────────────────────────────────────
import { heatBasis, heatBasisLabel, heatFor, leaguePercentile } from '../components/team/leagueHeat.ts';

test('heat: the league percentile wins when the API sent one', () => {
  const p = { bpr: 6.1, bpr_percentile: 0.98 };
  assert.deepEqual(heatFor(p, 'bpr', 0.5), { percentile: 0.98, source: 'league' });
  assert.equal(leaguePercentile(p, 'bpr'), 0.98);
});

test('heat: a zero league percentile is a percentile, not a missing one', () => {
  assert.deepEqual(heatFor({ dbpr: -3, dbpr_percentile: 0 }, 'dbpr', 0.9), { percentile: 0, source: 'league' });
});

test('heat: no league percentile falls back to the roster one (outside the pool, 2015-2019)', () => {
  assert.deepEqual(heatFor({ obpr: 1, obpr_percentile: null }, 'obpr', 0.25), { percentile: 0.25, source: 'roster' });
  assert.deepEqual(heatFor({ obpr: 1 }, 'obpr', 0.75), { percentile: 0.75, source: 'roster' });
});

test('heat: no value for the metric is never shaded', () => {
  assert.deepEqual(heatFor({ bpr: null, bpr_percentile: 0.5 }, 'bpr', 0.5), { percentile: null, source: null });
  assert.deepEqual(heatFor({ bpr: 1 }, 'bpr', null), { percentile: null, source: null });
});

test('heat basis: league, roster, mixed, none, and the legend wording', () => {
  assert.equal(heatBasis(['league', 'league', null]), 'league');
  assert.equal(heatBasis(['roster', null]), 'roster');
  assert.equal(heatBasis(['league', 'roster']), 'mixed');
  assert.equal(heatBasis([null, null]), null);
  assert.equal(heatBasisLabel('league'), 'all D-I players');
  assert.equal(heatBasisLabel('roster'), 'this roster');
  assert.equal(heatBasisLabel(null), 'this roster');
  assert.match(heatBasisLabel('mixed'), /this roster/);
});
