// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatGameDate, formatPercent, seasonYearFromDisplay } from '../components/team/format.ts';

test('formatGameDate keeps the stored calendar date', () => {
  assert.equal(formatGameDate('2026-11-26'), 'Nov 26');
  assert.equal(formatGameDate('2025-11-07'), 'Nov 7');
  assert.equal(formatGameDate('2026-01-01'), 'Jan 1');
  assert.equal(formatGameDate('2026-12-31'), 'Dec 31');
  assert.equal(formatGameDate('2026-03-08T00:00:00Z'), 'Mar 8');
});

test('formatGameDate matches the old en-US short format at noon (no zone shift)', () => {
  for (const d of ['2025-11-07', '2026-02-28', '2026-09-01', '2026-12-31']) {
    const old = new Date(`${d}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
    assert.equal(formatGameDate(d), old, d);
  }
});

test('formatGameDate passes odd input through', () => {
  assert.equal(formatGameDate(null), '');
  assert.equal(formatGameDate(''), '');
  assert.equal(formatGameDate('TBD'), 'TBD');
  assert.equal(formatGameDate('2026-13-01'), '2026-13-01');
});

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
