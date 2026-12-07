// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatMarginPoints, formatPercent, recordWithConference, seasonYearFromDisplay } from '../components/team/format.ts';

test('seasonYearFromDisplay', () => {
  assert.equal(seasonYearFromDisplay('2025-26'), 2026);
  assert.equal(seasonYearFromDisplay('2026-27'), 2027);
  assert.equal(seasonYearFromDisplay(''), undefined);
  assert.equal(seasonYearFromDisplay(undefined), undefined);
  assert.equal(seasonYearFromDisplay('abc'), undefined);
});

test('formatPercent', () => {
  assert.equal(formatPercent(0.0044), '0.4%');
  assert.equal(formatPercent(56.2), '56.2%');
  assert.equal(formatPercent(null), 'N/A');
});

test('formatMarginPoints: percentage points with a sign, no %', () => {
  assert.equal(formatMarginPoints(0.0044), '+0.4');     // Virginia 2026-27 FTR margin
  assert.equal(formatMarginPoints(0.104), '+10.4');
  assert.equal(formatMarginPoints(-0.0441), '-4.4');
  assert.equal(formatMarginPoints(0.0004), '0.0');     // rounds to zero: no sign
  assert.equal(formatMarginPoints(-0.0004), '0.0');
  assert.equal(formatMarginPoints(null), '—');
});

test('recordWithConference: conference W-L in brackets, a dash without one', () => {
  assert.equal(recordWithConference('9-1', '2-0'), '9-1 (2-0)');
  assert.equal(recordWithConference('9-1', '0-0'), '9-1 (0-0)');
  assert.equal(recordWithConference('31-5', null), '31-5 (—)');
  assert.equal(recordWithConference('31-5', undefined), '31-5 (—)');
});
