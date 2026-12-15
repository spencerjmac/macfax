import test from 'node:test';
import assert from 'node:assert/strict';
import { playerTableTabs, tabAfterSeasonChange } from './playerTableTabs.ts';
import { isBoxMprSeason } from '../../../packages/core/src/config/ncaa.ts';

const ids = (state) => playerTableTabs(state).map((t) => t.id);

test('Four Factors is offered outside 2020-2024 and unchanged there', () => {
  assert.deepEqual(ids({ hasAdvanced: true, boxMpr: false }), ['impact', 'traditional', 'advanced', 'fourfactors']);
  assert.deepEqual(ids({ hasAdvanced: false, boxMpr: false }), ['impact', 'traditional', 'fourfactors']);
  assert.equal(playerTableTabs({ hasAdvanced: false, boxMpr: false }).at(-1).label, 'Four Factors');
});

test('Four Factors is not offered in a box-MPR season', () => {
  assert.deepEqual(ids({ hasAdvanced: true, boxMpr: true }), ['impact', 'traditional', 'advanced']);
  for (const season of [2019, 2020, 2022, 2024, 2025, 2026, 2027]) {
    const boxMpr = isBoxMprSeason(season);
    assert.equal(ids({ hasAdvanced: true, boxMpr }).includes('fourfactors'), !(season >= 2020 && season <= 2024), String(season));
  }
});

test('a season change off Four Factors lands on Impact (Traditional with no MPR)', () => {
  const box = { hasAdvanced: true, boxMpr: true, hasBpr: true };
  assert.equal(tabAfterSeasonChange('fourfactors', box), 'impact');
  assert.equal(tabAfterSeasonChange('fourfactors', { ...box, hasBpr: false }), 'traditional');
  assert.equal(tabAfterSeasonChange('traditional', box), 'traditional');
  assert.equal(tabAfterSeasonChange('fourfactors', { ...box, boxMpr: false }), 'fourfactors');
});

test('On/Off sits after Impact, only when offered', () => {
  assert.deepEqual(ids({ hasAdvanced: true, boxMpr: false, onOff: true }), ['impact', 'onoff', 'traditional', 'advanced', 'fourfactors']);
  assert.equal(ids({ hasAdvanced: true, boxMpr: false }).includes('onoff'), false);
  assert.equal(tabAfterSeasonChange('onoff', { hasAdvanced: false, boxMpr: true, hasBpr: true, onOff: false }), 'impact');
});
