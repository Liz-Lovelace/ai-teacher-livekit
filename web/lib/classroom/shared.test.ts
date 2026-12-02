// The browser applies the lecturer's events by the same rules as the lecturer does
// (agent/src/lecturer/room/board.py, stage.py, floor.py, polls.py). The recordings in
// agent/tests/shared/ are the events of short test lessons and the state the lecturer
// came to (checked by agent/tests/test_shared_state.py). Here, a browser given those
// events must come to the same state as a browser given that state as a snapshot.

import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { ClassStore } from './store';
import type { ClassEvent, Snapshot } from './types';

const folder = new URL('../../../agent/tests/shared/', import.meta.url);
const recordings = readdirSync(folder).filter((name) => name.endsWith('.json'));

type Kept = Pick<Snapshot, 'board' | 'stage' | 'floor' | 'polls' | 'split' | 'asks' | 'group'>;
type Recording = { start: Kept; events: ClassEvent[]; state: Kept };

function snapshot(seq: number, state: Partial<Snapshot>): Snapshot {
  return {
    type: 'snapshot',
    seq,
    phase: 'teaching',
    plan: {},
    caption: null,
    pause: null,
    ...state,
  } as Snapshot;
}

/** A line as both sides keep it. Not how long it takes to be drawn, which only a
 *  browser that saw it arrive has. And a picture that has not failed is the same
 *  whether that is said (`failed: false`, as a snapshot says it) or left out (as a
 *  browser that saw it written has it). */
function line<L extends { kind: string; revealMs?: number; failed?: boolean }>(ln: L) {
  const { revealMs: _drawing, ...kept } = ln;
  return kept.kind === 'image' ? { ...kept, failed: kept.failed ?? false } : kept;
}

/** The state both sides keep, without what only a browser has (see `line`, and when
 *  a video is at by this browser's clock). A group that has not ended is the same
 *  whether that is said or left out. */
function shared(store: ClassStore) {
  const { board, stage, floor, polls, split, asks, group } = store.state;
  const saved: typeof board.saved = {};
  for (const [page, written] of Object.entries(board.saved)) saved[page] = written.map(line);
  const ink: typeof stage.ink = {};
  for (const [slide, written] of Object.entries(stage.ink)) ink[slide] = written.map(line);
  return {
    board: { ...board, lines: board.lines.map(line), saved },
    stage: {
      ...stage,
      ink,
      sound: { src: stage.sound.src, plays: stage.sound.plays },
      video: { ...stage.video, at: 0 },
    },
    floor,
    polls,
    split: split && {
      ...split,
      groups: split.groups.map((g) => ({ ...g, ended: g.ended ?? false })),
    },
    asks,
    group,
  };
}

describe('the browser and the lecturer agree', () => {
  it('has recordings to check', () => {
    expect(recordings.length).toBeGreaterThan(0);
  });

  for (const name of recordings) {
    it(`comes to the lecturer's state for ${name}`, () => {
      const recording = JSON.parse(readFileSync(new URL(name, folder), 'utf8')) as Recording;
      const last = recording.events[recording.events.length - 1]?.seq ?? 0;

      const followed = new ClassStore();
      followed.receive(snapshot(0, recording.start), 0);
      followed.receive({ type: 'events', events: recording.events }, 0);

      const told = new ClassStore();
      told.receive(snapshot(last, recording.state), 0);

      expect(followed.lastSeq).toBe(last);
      expect(shared(followed)).toEqual(shared(told));
    });
  }
});
