// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  CFB_CLAIM, CFB_DEFINITIONS, CFB_LABEL, CFB_METRICS, conferenceList, formatAsOf, formatValue, winShare,
} from './cfbRatings.ts';

test('formatValue signs, rounds and handles missing', () => {
  assert.equal(formatValue(29.14, true), '+29.1');
  assert.equal(formatValue(-24.26, true), '-24.3');
  assert.equal(formatValue(0, true), '0.0');
  assert.equal(formatValue(-0.04, true), '0.0');
  assert.equal(formatValue(38.94, false), '38.9');
  assert.equal(formatValue(null, true), null);
  assert.equal(formatValue(undefined, false), null);
});

test('formatAsOf does not shift the day', () => {
  assert.equal(formatAsOf('2026-12-08'), 'Dec 8, 2026');
  assert.equal(formatAsOf('2027-01-01'), 'Jan 1, 2027');
});

test('conferenceList is sorted and distinct', () => {
  const rows = [{ conference: 'SEC' }, { conference: 'ACC' }, { conference: 'SEC' }, { conference: '' }];
  assert.deepEqual(conferenceList(rows), ['ACC', 'SEC']);
});

test('winShare', () => {
  assert.equal(winShare({ wins: 3, losses: 1 }), 0.75);
  assert.equal(winShare({ wins: 0, losses: 0 }), 0);
});

test('header copy is the approved wording, and the page has no percentages or probabilities', () => {
  assert.equal(CFB_LABEL, 'MacFax CFB v0: margin-based; full model launches 2027');
  assert.equal(CFB_CLAIM, 'Since 2014, v0 predicted margins more accurately than Elo in 9 of 11 seasons (late-season, bowl and playoff games).');
  const copy = [CFB_LABEL, CFB_CLAIM, ...Object.values(CFB_METRICS).flatMap((m) => [m.label, m.tooltip, m.definition]),
    ...CFB_DEFINITIONS.flatMap((d) => [d.k, d.v])].join(' ').toLowerCase();
  assert.ok(!/%|percent|probab|odds|chance/.test(copy), copy);
});

test('metric directions', () => {
  assert.equal(CFB_METRICS.adj_points_against.better, 'lower');
  assert.equal(CFB_METRICS.rating.better, 'higher');
  assert.equal(CFB_METRICS.sos_played.better, 'neutral');
});
