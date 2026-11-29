// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatPercent, seasonYearFromDisplay } from '../components/team/format.ts';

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
