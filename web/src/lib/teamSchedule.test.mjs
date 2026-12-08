// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  FACTOR_BETTER, factorPercentile, factorStats, factorValue, gameHref, isPlayed, madeAttempted, normalCdf, resultText,
  shotLine, signed2, signed1, gameScorePercentile, GAME_SCORE_CUTOFF,
} from '../components/team/schedule.ts';

const g = (o) => ({ opponent_is_d1: true, game_id: 1, result: 'W', pts: 78, margin: 4, went_to_ot: false, ...o });

test('row basics', () => {
  assert.equal(gameHref({ game_id: 128786 }), '/ncaa/games/128786');
  assert.equal(gameHref({ game_id: null }), null);
  assert.equal(resultText(g({})), 'W 78-74');
  assert.equal(resultText(g({ result: 'L', pts: 61, margin: -9, went_to_ot: true })), 'L 61-70 OT');
  assert.equal(signed2(0.6759999999999999), '+0.68');
  assert.equal(signed2(-0.4249), '-0.42');
  assert.equal(signed2(0.001), '0.00');
  assert.equal(signed2(null), '—');
  assert.equal(madeAttempted(24, 48), '24-48');
});

test('shooting cell and played games', () => {
  assert.equal(shotLine(11, 28, 39.3), '11-28 (39.3)');
  assert.equal(shotLine(0, 0, null), '0-0 (—)');   // no attempts: no percentage
  assert.equal(shotLine(null, null, null), '—');
  assert.deepEqual(['W', 'L', '-', null].map((result) => isPlayed({ result })), [true, true, false, false]);
});

test('DRB is 100 - opponent ORB%', () => {
  assert.equal(factorValue(g({ opp_orb_pct: 34.4 }), 'drb_pct'), 65.6);
  assert.equal(factorValue(g({ opp_orb_pct: null }), 'drb_pct'), null);
});

test('normalCdf', () => {
  assert.ok(Math.abs(normalCdf(0) - 0.5) < 1e-7);
  assert.ok(Math.abs(normalCdf(1) - 0.841345) < 1e-6);
  assert.ok(Math.abs(normalCdf(-1.96) - 0.024998) < 1e-6);
});

test('heat against the team average, direction handled, non-D1 left out', () => {
  const games = [40, 45, 50, 55, 60].map((v) => g({ efg_pct: v, opp_efg_pct: v, tov_pct: v }));
  const nonD1 = g({ opponent_is_d1: false, efg_pct: 90, opp_efg_pct: 90, tov_pct: 90 });
  const all = [...games, nonD1];
  const s = factorStats(all, 'efg_pct');
  assert.equal(s.n, 5);                     // non-D1 not in the average
  assert.equal(s.mean, 50);
  const best = games[4];                    // 60: above average
  assert.ok(factorPercentile(best, 'efg_pct', s) > 0.8);                                   // higher eFG: good
  assert.ok(factorPercentile(best, 'opp_efg_pct', factorStats(all, 'opp_efg_pct')) < 0.2); // higher opp eFG: bad
  assert.ok(factorPercentile(best, 'tov_pct', factorStats(all, 'tov_pct')) < 0.2);         // higher TOV%: bad
  assert.ok(Math.abs(factorPercentile(games[2], 'efg_pct', s) - 0.5) < 1e-6);               // at the mean: unshaded
  assert.equal(factorPercentile(nonD1, 'efg_pct', s), null);                                // non-D1: no heat
  assert.equal(FACTOR_BETTER.opp_tov_pct, 'higher');                                        // forced turnovers
});

test('too few games or no spread: no heat', () => {
  const two = [g({ efg_pct: 40 }), g({ efg_pct: 60 })];
  assert.equal(factorPercentile(two[1], 'efg_pct', factorStats(two, 'efg_pct')), null);
  const flat = [50, 50, 50].map((v) => g({ efg_pct: v }));
  assert.equal(factorPercentile(flat[0], 'efg_pct', factorStats(flat, 'efg_pct')), null);
});

test('Game Score: signed one decimal, shading symmetric around 0 and strongest at the cutoff', () => {
  assert.equal(signed1(24.32), '+24.3');
  assert.equal(signed1(-8), '-8.0');
  assert.equal(signed1(0.04), '0.0');
  assert.equal(signed1(null), '—');
  assert.equal(gameScorePercentile(null), null);
  assert.equal(gameScorePercentile(0), 0.5);
  assert.ok(Math.abs(gameScorePercentile(10) + gameScorePercentile(-10) - 1) < 1e-9);
  assert.equal(gameScorePercentile(GAME_SCORE_CUTOFF), 0.95);           // the strongest heat band starts at .95
  assert.equal(gameScorePercentile(70), 0.95);
  assert.ok(1 - gameScorePercentile(-GAME_SCORE_CUTOFF) >= 0.95);
});
