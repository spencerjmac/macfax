// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { statLines, wholePercents, wholeScores, rankOf, STAT_ROWS } from './matchupSlide.ts';

const row = (slug, o) => ({ team_slug: slug, adj_o: 100, adj_d: 100, efg_pct: 50, tov_pct: 18, orb_pct: 30, ftr: 33, ...o });
const rows = [row('a', { adj_o: 120, adj_d: 90 }), row('b', { adj_o: 110, adj_d: 95 }), row('c', { adj_o: 130, adj_d: 99 })];

test('rank counts strictly better teams; low is better for defense and turnovers', () => {
  assert.equal(rankOf(rows, 'a', STAT_ROWS[0]), 2);
  assert.equal(rankOf(rows, 'c', STAT_ROWS[0]), 1);
  assert.equal(rankOf(rows, 'a', STAT_ROWS[1]), 1);
  assert.equal(rankOf(rows, 'c', STAT_ROWS[1]), 3);
});

test('stat lines: six rows, better side has the better rank, ties are null', () => {
  const lines = statLines(rows, 'a', 'b');
  assert.equal(lines.length, 6);
  assert.equal(lines[0].better, 'a');
  assert.equal(lines[1].better, 'a');
  assert.equal(lines[2].better, null);
  assert.deepEqual(lines[0].a, { text: '120.0', rank: 2 });
  assert.equal(lines[3].a.text, '18.0%');
});

test('a missing team or value throws', () => {
  assert.throws(() => statLines(rows, 'a', 'zzz'));
  assert.throws(() => statLines([row('a', {}), row('b', { ftr: null })], 'a', 'b'));
});

test('percentages sum to 100', () => {
  for (const p of [0, 0.004, 0.495, 0.5, 0.505, 0.552, 0.9996, 1]) {
    const [a, b] = wholePercents(p);
    assert.equal(a + b, 100);
  }
  assert.deepEqual(wholePercents(0.552), [55, 45]);
});

test('scores never tie; the projected winner keeps the lead', () => {
  assert.deepEqual(wholeScores(74.1, 72.7, 1.4), [74, 73]);
  assert.deepEqual(wholeScores(73.4, 73.1, 0.3), [74, 73]);
  assert.deepEqual(wholeScores(73.1, 73.4, -0.3), [73, 74]);
});
