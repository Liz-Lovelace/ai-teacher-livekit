'use client';

import * as React from 'react';
import { BoardView } from './BoardView';
import type { BoardLine, BoardState, Said } from './types';

// Looking back. A student who looked away for a moment can read what was said since
// they joined, and look at earlier pages of the board, without changing what the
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

export function LookBack({
  board,
  said,
  onClose,
}: {
  board: BoardState;
  said: Said[];
  onClose: () => void;
}) {
  const pages = boardPages(board);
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
  }, [said.length]);

  return (
    <aside className="ch-back" aria-label="Looking back">
      <div className="ch-back-top">
        <strong>Looking back</strong>
        <button className="ch-button" onClick={onClose}>
          Back to the class
        </button>
      </div>
      <section className="ch-back-board">
        <h3>The board</h3>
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
      <section className="ch-back-said">
        <h3>What was said</h3>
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
