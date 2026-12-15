import test from 'node:test';
import assert from 'node:assert/strict';
import { advance, championId, isChanged, resolveBracket, roundColumns, scoreFor, winnerTag } from './cfbBracket.ts';

// A four-team bracket: (1 v 4), (2 v 3), final. The better seed is always our pick; 2 v 3 is a lean.
const pairing = (h, a) => ({
  home_id: h, away_id: a, home_score: h < a ? 30 : 20, away_score: h < a ? 20 : 30,
  pick_id: Math.min(h, a), lean: Math.abs(h - a) === 1,
});
const slot = (name, round, home_from, away_from, pairings, result = null) =>
  ({ slot: name, round, bowl: null, site: null, date: null, neutral: true, home_from, away_from, result, pairings });

function bracket(results = {}) {
  return {
    teams: [1, 2, 3, 4].map((n) => ({ team_id: n, seed: n, name: `T${n}` })),
    slots: [
      slot('A', 'semifinal', 'seed:1', 'seed:4', [pairing(1, 4)], results.A),
      slot('B', 'semifinal', 'seed:2', 'seed:3', [pairing(2, 3)], results.B),
      slot('F', 'championship', 'winner:A', 'winner:B',
        [pairing(1, 2), pairing(1, 3), pairing(4, 2), pairing(4, 3)], results.F),
    ],
    picks: { A: 1, B: 2, F: 1 },
    champion_id: 1,
  };
}

test('default view is our bracket', () => {
  const data = bracket();
  const games = resolveBracket(data, {});
  assert.deepEqual([games.A.winnerId, games.B.winnerId, games.F.winnerId], [1, 2, 1]);
  assert.equal(isChanged(data, {}), false);
  assert.equal(winnerTag(games.A), 'WINNER');
  assert.equal(winnerTag(games.B), 'LEAN');
  assert.equal(scoreFor(games.F, 1), 30);
});

test('advancing a team recomputes downstream games from the pairings', () => {
  const data = bracket();
  const picks = advance(data, {}, 'A', 4);
  const games = resolveBracket(data, picks);
  assert.deepEqual([games.F.homeId, games.F.awayId], [4, 2]);
  assert.equal(games.F.winnerId, 2);
  assert.equal(scoreFor(games.F, 4), 20);
  assert.equal(winnerTag(games.A), 'YOUR PICK');
  assert.equal(championId(data, picks), 2);
  assert.equal(isChanged(data, picks), true);
  assert.equal(isChanged(data, {}), false); // Reset is just no picks
});

test('a later pick is dropped once its team no longer reaches the game', () => {
  const data = bracket();
  let picks = advance(data, {}, 'F', 2);
  assert.deepEqual(picks, { F: 2 });
  picks = advance(data, picks, 'B', 3);
  assert.deepEqual(picks, { B: 3 });
  picks = advance(data, picks, 'B', 2);
  assert.equal(championId(data, picks), 1);
});

test('a later pick survives a change that keeps its team in the game', () => {
  const data = bracket();
  const picks = advance(data, advance(data, {}, 'F', 2), 'A', 4);
  assert.deepEqual(picks, { F: 2, A: 4 });
});

test('a played game is locked at its real score', () => {
  const data = bracket({ A: { winner_id: 4, scores: { 1: 17, 4: 24 } } });
  const games = resolveBracket(data, {});
  assert.equal(games.A.winnerId, 4);
  assert.equal(scoreFor(games.A, 4), 24);
  assert.equal(winnerTag(games.A), 'FINAL');
  assert.deepEqual(advance(data, {}, 'A', 1), {});
});

test('a team that is not in the game cannot be advanced', () => {
  assert.deepEqual(advance(bracket(), {}, 'F', 4), {});
});

test('columns run from the first round to the title game', () => {
  assert.deepEqual(roundColumns(bracket()).map((c) => c.map((s) => s.slot)), [['A', 'B'], ['F']]);
});
