// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  FOOTNOTE, buildSheet, netReference, recordText, scoreText, tally, valueText,
} from '../components/team/resume.ts';

let n = 0;
const g = (o) => ({
  game_id: ++n, game_date: '2026-01-01', opponent_name: 'X', opponent_rank: 50, quadrant: 'Q2', home_away: 'H',
  result: 'W', margin: 5, pts: 70, game_value: 0.1, went_to_ot: false, ...o,
});

test('records count only W and L, never "anything that is not W"', () => {
  assert.deepEqual(tally([{ result: 'W' }, { result: 'L' }, { result: '-' }, { result: null }, { result: 'L' }]), { w: 1, l: 2 });
  assert.equal(recordText({ w: 3, l: 1 }), '3–1');
});

test('Howard 2020-21: Q2 0-1, Q3 0-2, Q4 1-0; the unranked Queens loss is in no quad', () => {
  const sheet = buildSheet([
    g({ opponent_name: 'Belmont', opponent_rank: 75, quadrant: 'Q2', result: 'L', home_away: 'N', margin: -17, pts: 78, game_value: -0.577 }),
    g({ opponent_name: 'Queens', opponent_rank: null, quadrant: null, result: 'L', home_away: 'N', margin: -14, pts: 71, game_value: -0.501 }),
    g({ opponent_name: 'George Mason', opponent_rank: 128, quadrant: 'Q3', result: 'L', home_away: 'N', margin: -14, pts: 70, game_value: -0.718 }),
    g({ opponent_name: 'Bellarmine', opponent_rank: 147, quadrant: 'Q3', result: 'L', margin: -21, pts: 63, game_value: -0.819 }),
    g({ opponent_name: 'Hampton', opponent_rank: 304, quadrant: 'Q4', result: 'W', margin: 5, pts: 81, game_value: 0.036 }),
    g({ opponent_name: 'Canceled', quadrant: 'Q4', result: '-', margin: 0, pts: 0 }),   // a 0-0 row is never a loss
  ]);
  assert.deepEqual(['Q1', 'Q2', 'Q3', 'Q4'].map((q) => recordText(sheet.quads[q].record)), ['0–0', '0–1', '0–2', '1–0']);
  assert.deepEqual(sheet.unplaced.map((x) => x.opponent_name), ['Queens']);
  assert.deepEqual(sheet.splits, { H: { w: 1, l: 1 }, A: { w: 0, l: 0 }, N: { w: 0, l: 3 } });
  // Queens (no quad) stays out of the worst losses; the rest sort by game value
  assert.deepEqual(sheet.worstLosses.map((x) => x.opponent_name), ['Bellarmine', 'George Mason', 'Belmont']);
  assert.deepEqual(sheet.bestWins.map((x) => x.opponent_name), ['Hampton']);
});

test('quad games list best opponent first; best wins and worst losses cap at 5 by game value', () => {
  const wins = [0.9, 0.2, 0.7, 0.5, 0.3, 0.8, 0.1].map((v, i) => g({ opponent_name: `W${i}`, opponent_rank: 10 + i, quadrant: 'Q1', game_value: v }));
  const losses = [-0.2, -0.9, -0.5, -0.1, -0.6, -0.4].map((v, i) => g({ opponent_name: `L${i}`, opponent_rank: 200 - i, quadrant: 'Q4', result: 'L', margin: -3, game_value: v }));
  const sheet = buildSheet([...wins, ...losses]);
  assert.deepEqual(sheet.quads.Q1.games.map((x) => x.opponent_rank), [10, 11, 12, 13, 14, 15, 16]);
  assert.deepEqual(sheet.bestWins.map((x) => x.game_value), [0.9, 0.8, 0.7, 0.5, 0.3]);
  assert.deepEqual(sheet.worstLosses.map((x) => x.game_value), [-0.9, -0.6, -0.5, -0.4, -0.2]);
});

test('NET is a reference only when a real rank is stored', () => {
  assert.equal(netReference(12), 12);
  assert.equal(netReference(null), null);
  assert.equal(netReference(undefined), null);
  assert.equal(netReference(0), null);
  assert.equal(netReference(Number.NaN), null);
});

test('text helpers', () => {
  assert.equal(valueText(0.6759), '+0.68');
  assert.equal(valueText(-0.4249), '-0.42');
  assert.equal(valueText(null), '—');
  assert.equal(scoreText({ pts: 78, margin: 4, went_to_ot: false }), '78-74');
  assert.equal(scoreText({ pts: 61, margin: -9, went_to_ot: true }), '61-70 OT');
  assert.match(FOOTNOTE, /^Quadrants use the Macfax rating rank with the NCAA's site-adjusted ranges/);
});
