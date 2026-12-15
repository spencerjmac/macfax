import test from 'node:test';
import assert from 'node:assert/strict';
import { onOffCells, signed1, sortOnOffRows } from './onOff.ts';

const side = (net, poss = 200) => ({ net, poss });
const row = (name, minutes, on, off, diff) => ({ player_name: name, minutes, on, off, on_off_net: diff });

test('signed1 signs, rounds and dashes', () => {
  assert.deepEqual([signed1(12.34), signed1(-3.06), signed1(0.02), signed1(-0.04), signed1(null)],
    ['+12.3', '-3.1', '0.0', '0.0', '—']);
});

test('cells show "—" below the minimum (null difference)', () => {
  const cells = onOffCells(row('A', 512.4, side(8.25, 1100), side(null, 0), null));
  assert.deepEqual(cells, { minutes: '512', onPoss: '1100', onNet: '+8.3', offNet: '—', onOff: '—' });
});

test('sorting puts missing values last both ways', () => {
  const rows = [row('B', 10, side(1), side(1), null), row('A', 30, side(2), side(1), 5), row('C', 20, side(3), side(1), -2)];
  const names = (k, desc) => sortOnOffRows(rows, k, desc).map((r) => r.player_name);
  assert.deepEqual(names('minutes', true), ['A', 'C', 'B']);
  assert.deepEqual(names('on_off_net', true), ['A', 'C', 'B']);
  assert.deepEqual(names('on_off_net', false), ['C', 'A', 'B']);
  assert.deepEqual(names('player_name', false), ['A', 'B', 'C']);
});
