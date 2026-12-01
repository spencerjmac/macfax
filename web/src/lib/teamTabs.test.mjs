// node --test --experimental-strip-types src/lib/*.test.mjs   (npm test)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { TAB_IDS, parseTab, tabQuery } from '../components/team/tabs.ts';

test('final tab ids: Charts, Four Factors and Off/Def gone', () => {
  assert.deepEqual([...TAB_IDS].sort(), ['overview', 'players', 'resume', 'schedule', 'team-stats']);
});

test('parseTab: known ids open their tab; missing or unknown means overview', () => {
  for (const id of TAB_IDS) assert.equal(parseTab(id), id);
  assert.equal(parseTab(null), 'overview');
  assert.equal(parseTab(undefined), 'overview');
  assert.equal(parseTab(''), 'overview');
  assert.equal(parseTab('charts'), 'overview');
  assert.equal(parseTab('offense-defense'), 'overview');   // folded into team-stats (1.4); never shipped
  assert.equal(parseTab('four-factors'), 'overview');
  assert.equal(parseTab('game-log'), 'overview');
  assert.equal(parseTab('RESUME'), 'overview');
});

test('tabQuery keeps ?season= and other params', () => {
  assert.equal(tabQuery('', 'resume'), '?tab=resume');
  assert.equal(tabQuery('season=2026', 'resume'), '?season=2026&tab=resume');
  assert.equal(tabQuery('season=2026&tab=schedule', 'players'), '?season=2026&tab=players');
  assert.equal(tabQuery('tab=resume&season=2026&x=1', 'overview'), '?tab=overview&season=2026&x=1');
});

test('seasonQuery keeps ?tab=', async () => {
  const { seasonQuery } = await import('../components/team/tabs.ts');
  assert.equal(seasonQuery('season=2027&tab=resume', 2026), '?season=2026&tab=resume');
  assert.equal(seasonQuery('tab=schedule', 2026), '?tab=schedule&season=2026');
  assert.equal(seasonQuery('', 2027), '?season=2027');
});
