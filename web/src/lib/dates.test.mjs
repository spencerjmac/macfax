// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test). Run with TZ=America/Denver too.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatDateOnly, formatGameDate, parseDateOnly } from './dates.ts';

test('formatGameDate keeps the stored calendar date', () => {
  assert.equal(formatGameDate('2026-11-26'), 'Nov 26');
  assert.equal(formatGameDate('2025-11-07'), 'Nov 7');
  assert.equal(formatGameDate('2026-01-01'), 'Jan 1');
  assert.equal(formatGameDate('2026-12-31'), 'Dec 31');
  assert.equal(formatGameDate('2026-09-01'), 'Sep 1');
});

test('same output as the old local-time parse at noon (no zone shift possible)', () => {
  const opts = [
    { month: 'short', day: 'numeric' },
    { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' },
  ];
  for (const d of ['2025-11-07', '2026-02-28', '2026-03-08', '2026-11-01', '2026-12-31']) {
    for (const o of opts) {
      assert.equal(formatDateOnly(d, o), new Date(`${d}T12:00:00`).toLocaleDateString('en-US', o), `${d} ${JSON.stringify(o)}`);
    }
  }
});

test('game detail format', () => {
  assert.equal(formatDateOnly('2026-11-26', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' }),
    'Thu, Nov 26, 2026');
});

test('odd input passes through', () => {
  assert.equal(formatGameDate(null), '');
  assert.equal(formatGameDate(''), '');
  assert.equal(formatGameDate('TBD'), 'TBD');
  assert.equal(formatGameDate('2026-13-01'), '2026-13-01');
  assert.equal(formatGameDate('2026-02-30'), '2026-02-30');
  assert.equal(parseDateOnly('2026-11-29T10:02:37Z')?.toISOString(), '2026-11-29T00:00:00.000Z');
});
