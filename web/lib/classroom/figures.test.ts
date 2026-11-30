// Figures, the pointer and looking back, as the browser keeps and draws them. That the
// browser and the lecturer come to the same board is checked by shared.test.ts, which
// has a recording with figures in it (agent/tests/shared/figures.json).

import { describe, expect, it } from 'vitest';
import { isFlow, isPlot, isTable, ticks } from './Figure';
import { boardPages } from './LookBack';
import { ClassStore, emptyState, reduceBoard } from './store';
import type { BoardState, ClassEvent, Snapshot } from './types';

let seq = 0;
const ev = (e: Record<string, unknown>) => ({ seq: ++seq, t: 0, ...e }) as ClassEvent;
const write = (id: string, more: Record<string, unknown> = {}) =>
  ev({ type: 'board.write', id, kind: 'text', content: id, ...more });

function after(...events: ClassEvent[]): BoardState {
  return events.reduce(reduceBoard, emptyState.board);
}

describe('the pointer', () => {
  it('is beside a line on the page showing, until it is moved or put away', () => {
    let board = after(write('a'), write('b'), ev({ type: 'board.point', id: 'a' }));
    expect(board.pointer).toBe('a');
    board = reduceBoard(board, ev({ type: 'board.point', id: 'b', part: 'inner' }));
    expect(board.pointer).toBe('b.inner');
    expect(reduceBoard(board, ev({ type: 'board.point', id: 'not-there' })).pointer).toBe(
      'b.inner',
    );
    expect(reduceBoard(board, ev({ type: 'board.point', id: '' })).pointer).toBe('');
  });

  it('goes when its line is erased, and when the page changes', () => {
    const board = after(write('a'), write('b'), ev({ type: 'board.point', id: 'a' }));
    expect(reduceBoard(board, ev({ type: 'board.erase', id: 'b' })).pointer).toBe('a');
    expect(reduceBoard(board, ev({ type: 'board.erase', id: 'a' })).pointer).toBe('');
    const wiped = reduceBoard(board, ev({ type: 'board.clear' }));
    expect(wiped.pointer).toBe('');
    expect(reduceBoard(wiped, ev({ type: 'board.show', page: 0 })).pointer).toBe('');
  });
});

describe('figures', () => {
  const plot = {
    x: [-1, 1],
    y: [0, 1],
    curves: [{ label: 'x^2', points: [[0, 0], null] }],
    points: [],
  };

  it('are kept with their line, and sent to someone who joins late', () => {
    const board = after(write('g', { kind: 'plot', content: 'x^2', figure: plot }));
    expect(board.lines[0].figure).toEqual(plot);
    const store = new ClassStore();
    store.receive({
      type: 'snapshot',
      seq: 3,
      phase: 'teaching',
      plan: {},
      caption: null,
      pause: null,
      board: { page: 0, top: 0, pointer: 'g', lines: board.lines, saved: {} },
    } as Snapshot);
    expect(store.state.board.pointer).toBe('g');
    expect(store.state.board.lines[0].figure).toEqual(plot);
  });

  it('are only drawn if they are what they should be', () => {
    expect(isPlot(plot)).toBe(true);
    expect(isPlot({ ...plot, x: [1, 1] })).toBe(false);
    expect(isPlot({ ...plot, y: [0, 'a'] })).toBe(false);
    expect(isPlot(null)).toBe(false);
    expect(isTable({ rows: [['a', 'b']] })).toBe(true);
    expect(isTable({ rows: [['a', 1]] })).toBe(false);
    expect(isTable(plot)).toBe(false);
    expect(isFlow({ chart: 'graph LR\nA --> B' })).toBe(true);
    expect(isFlow({ chart: '' })).toBe(false);
  });

  it('have round numbers along their axes', () => {
    expect(ticks(-3, 3)).toEqual([-3, -2, -1, 0, 1, 2, 3]);
    expect(ticks(0, 1)).toEqual([0, 0.2, 0.4, 0.6, 0.8, 1]);
    expect(ticks(-6.12, 10.12, 5)).toEqual([-5, 0, 5, 10]);
    expect(ticks(2, 2)).toEqual([]);
    expect(ticks(0, Infinity)).toEqual([]);
  });
});

describe('looking back', () => {
  it('keeps what was said, through a new snapshot, each sentence once', () => {
    const store = new ClassStore();
    const snapshot = (at: number) =>
      ({
        type: 'snapshot',
        seq: at,
        phase: 'teaching',
        plan: {},
        caption: null,
        pause: null,
        board: { page: 0, top: 0, lines: [], saved: {} },
      }) as Snapshot;
    const say = (n: number, id: string, text: string) =>
      ({ seq: n, t: 0, type: 'say', id, text }) as ClassEvent;
    store.receive(snapshot(0), 0);
    store.receive({ type: 'events', events: [say(1, 'a', 'One.'), say(2, 'b', 'Two.')] }, 0);
    // Cut off by a helper and said again: the same sentence, not a second one.
    store.receive({ type: 'events', events: [say(3, 'b', 'Two.')] }, 0);
    expect(store.state.said.map((s) => s.text)).toEqual(['One.', 'Two.']);
    store.lose();
    store.receive(snapshot(5), 0);
    expect(store.state.said.map((s) => s.text)).toEqual(['One.', 'Two.']);
    expect(store.state.board.pointer).toBe('');
  });

  it('lists the pages of the board that have something on them, by title', () => {
    const title = (text: string) => write('_title', { kind: 'title', content: text });
    const board = after(
      title('Volume'),
      write('a'),
      ev({ type: 'board.clear' }),
      write('b'),
      ev({ type: 'board.clear' }),
      title('A problem'),
      ev({ type: 'board.clear' }),
    );
    expect(boardPages(board)).toEqual([
      { page: 0, name: 'Volume' },
      { page: 1, name: 'Page 2' },
      { page: 2, name: 'A problem' },
    ]);
  });
});
