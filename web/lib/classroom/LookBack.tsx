'use client';

import * as React from 'react';
import { BoardView } from './BoardView';
import { SlidesView } from './SlidesView';
import type { BoardLine, BoardState, Said, StageState } from './types';

// Looking back. A student who looked away for a moment can read what was said since
// they joined, and look at earlier pages of the board and slides, without changing what the
// class sees. The class goes on beside it, and its sound does not stop.

/** The pages of the board that have anything on them, oldest first, with a name. */
export function boardPages(board: BoardState): { page: number; name: string }[] {
  const title = (lines: BoardLine[]) => lines.find((ln) => ln.kind === 'title')?.content;
  const pages = new Map<number, BoardLine[]>();
  for (const [page, lines] of Object.entries(board.saved)) pages.set(Number(page), lines);
  if (board.lines.length > 0) pages.set(board.page, board.lines);
  return [...pages.entries()]
    .filter(([, lines]) => lines.length > 0)
    .sort(([a], [b]) => a - b)
    .map(([page, lines], i) => ({ page, name: title(lines) ?? `Page ${i + 1}` }));
}

/** The slides the class has been shown, each with the furthest step it has been shown. */
export function shownSlides(stage: StageState): { n: number; step: number; name: string }[] {
  return Object.entries(stage.seen)
    .map(([n, step]) => ({ n: Number(n), step, slide: stage.deck?.slides[Number(n) - 1] }))
    .filter(({ slide }) => slide !== undefined)
    .sort((a, b) => a.n - b.n)
    .map(({ n, step, slide }) => ({ n, step, name: slide!.title || `Slide ${n}` }));
}

type Tab = 'slides' | 'board' | 'said';
const TABS: [Tab, string][] = [
  ['slides', 'Slides'],
  ['board', 'Board'],
  ['said', 'What was said'],
];

function SlidesBack({ stage }: { stage: StageState }) {
  const shown = shownSlides(stage);
  const [chosen, setChosen] = React.useState<{ n: number; step: number } | null>(null);
  if (shown.length === 0) return <p className="ch-back-none">No slides have been shown yet.</p>;
  const at = shown.find((s) => s.n === chosen?.n) ?? shown[shown.length - 1];
  const step = chosen?.n === at.n ? Math.min(chosen.step, at.step) : at.step;
  return (
    <section className="ch-back-board">
      <div className="ch-back-pages">
        {shown.map((s) => (
          <button
            key={s.n}
            className="ch-button"
            aria-pressed={s.n === at.n}
            onClick={() => setChosen({ n: s.n, step: s.step })}
          >
            {s.name}
          </button>
        ))}
      </div>
      <div className="ch-back-slide">
        <SlidesView stage={stage} slide={at.n} step={step} />
      </div>
      {at.step > 1 ? (
        <div className="ch-back-pages">
          <button
            className="ch-button"
            disabled={step <= 1}
            onClick={() => setChosen({ n: at.n, step: step - 1 })}
          >
            Earlier step
          </button>
          <button
            className="ch-button"
            disabled={step >= at.step}
            onClick={() => setChosen({ n: at.n, step: step + 1 })}
          >
            Later step
          </button>
        </div>
      ) : null}
    </section>
  );
}

export function LookBack({
  board,
  stage,
  said,
  onClose,
}: {
  board: BoardState;
  stage: StageState;
  said: Said[];
  onClose: () => void;
}) {
  const pages = boardPages(board);
  // One thing at a time, so that each has the whole panel. It opens on what the class
  // is looking at.
  const [tab, setTab] = React.useState<Tab>(
    stage.rows.flat().some((pane) => pane.source === 'slides') ? 'slides' : 'board',
  );
  const [chosen, setChosen] = React.useState<number | null>(null);
  // The page looked at stays put while the class moves on. If none is chosen, or the
  // chosen one has gone (the lecturer started again), it is the one showing now.
  const page = pages.some((p) => p.page === chosen) ? (chosen as number) : board.page;
  // The newest sentence is kept in view, unless the student has scrolled up to read:
  // then the list stays where they put it.
  const list = React.useRef<HTMLOListElement>(null);
  const atEnd = React.useRef(true);
  React.useLayoutEffect(() => {
    const el = list.current;
    if (el && atEnd.current) el.scrollTop = el.scrollHeight;
  }, [said.length, tab]);

  return (
    <aside className="ch-back" aria-label="Looking back">
      <div className="ch-back-top">
        <strong>Looking back</strong>
        <button className="ch-button" onClick={onClose}>
          Back to the class
        </button>
      </div>
      <div className="ch-back-tabs">
        {TABS.map(([name, label]) => (
          <button
            key={name}
            className="ch-button"
            aria-pressed={tab === name}
            onClick={() => setTab(name)}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === 'slides' ? <SlidesBack stage={stage} /> : null}
      <section className="ch-back-board" hidden={tab !== 'board'}>
        {pages.length === 0 ? (
          <p className="ch-back-none">Nothing has been written yet.</p>
        ) : (
          <>
            <div className="ch-back-pages">
              {pages.map((p) => (
                <button
                  key={p.page}
                  className="ch-button"
                  aria-pressed={p.page === page}
                  onClick={() => setChosen(p.page)}
                >
                  {p.name}
                  {p.page === board.page ? ' (now)' : ''}
                </button>
              ))}
            </div>
            <div className="ch-back-page">
              <BoardView board={board} page={page} still />
            </div>
          </>
        )}
      </section>
      <section className="ch-back-said" hidden={tab !== 'said'}>
        {said.length === 0 ? (
          <p className="ch-back-none">Nothing has been said since you joined.</p>
        ) : (
          <ol
            ref={list}
            onScroll={(e) => {
              const el = e.currentTarget;
              atEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
            }}
          >
            {said.map((s) => (
              <li key={s.id}>{s.text}</li>
            ))}
          </ol>
        )}
      </section>
    </aside>
  );
}
