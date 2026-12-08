// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { scheduleSnapshot, sitePrefix, tipText, winPctText } from '../components/team/upcoming.ts';

const data = (games, summary = { projected_record: '27-5', remaining_sos_rank: 87 }) => ({ games, summary });
const plain = (s) => s.replace(/[  ]/g, ' ');

test('snapshot values need upcoming games', () => {
  assert.deepEqual(scheduleSnapshot(data([{}])), { record: '27-5', sos: '#87' });
  // a finished season: the API still sends the final record, which must not show as a projection
  assert.deepEqual(scheduleSnapshot(data([])), { record: null, sos: null });
  assert.deepEqual(scheduleSnapshot(null), { record: null, sos: null });
  assert.deepEqual(scheduleSnapshot(data([{}], { projected_record: null, remaining_sos_rank: null })), { record: null, sos: null });
});

test('tip time in Eastern, TBA when blank', () => {
  assert.equal(plain(tipText('2026-12-10T03:00:00Z')), '10:00 PM ET');
  assert.equal(plain(tipText('2027-03-20T16:30:00Z')), '12:30 PM ET');   // daylight time
  assert.equal(tipText(null), 'TBA');
  assert.equal(tipText('not a time'), 'TBA');
});

test('win percent and site prefix', () => {
  assert.equal(winPctText(0.485), '49%');
  assert.equal(winPctText(0.999), '>99%');
  assert.equal(winPctText(0.001), '<1%');
  assert.equal(winPctText(null), '—');
  assert.deepEqual(['home', 'away', 'neutral'].map(sitePrefix), ['vs ', 'at ', 'vs ']);
});
