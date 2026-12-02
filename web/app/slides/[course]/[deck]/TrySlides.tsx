'use client';

import * as React from 'react';
import { SlidesView } from '@/lib/classroom/SlidesView';
import { SoundPlayer } from '@/lib/classroom/SoundPlayer';
import { emptyStage, reduceStage } from '@/lib/classroom/store';
import type { ClassEvent, Deck, StageState } from '@/lib/classroom/types';

type DistributiveOmit<T, K extends PropertyKey> = T extends unknown ? Omit<T, K> : never;

/** Look through a deck with buttons or the arrow keys. It uses the same rules as a
 *  class does. */
export function TrySlides({ deck }: { deck: Deck }) {
  const [half, setHalf] = React.useState(false);
  const [stage, send] = React.useReducer(
    // Events as the lecturer sends them, without the number and time it gives each.
    (now: StageState, events: DistributiveOmit<ClassEvent, 'seq' | 't'>[]) =>
      events.reduce((s, ev) => reduceStage(s, ev as ClassEvent, Date.now()), now),
    { ...emptyStage, rows: [[{ source: 'slides' as const }]], deck, seen: { 1: 1 } },
  );
  const at = stage.steps[stage.slide]?.at ?? 1;
  const last = deck.slides[stage.slide - 1]?.steps ?? 1;

  // A step's sound plays as the class reaches it, as `stage_events` sends it.
  const sound = (n: number, step: number): { type: 'sound.play'; src: string }[] => {
    const src = deck.slides[n - 1]?.sounds?.[String(step)];
    return src ? [{ type: 'sound.play', src }] : [];
  };
  const next = () => {
    if (at < last) send([{ type: 'slides.step', at: at + 1 }, ...sound(stage.slide, at + 1)]);
    else if (stage.slide < deck.slides.length) {
      const n = stage.slide + 1;
      send([{ type: 'slides.go', n }, ...(stage.seen[n] ? [] : sound(n, 1))]);
    }
  };
  const back = () => {
    if (at > 1) send([{ type: 'slides.step', at: at - 1 }]);
    else send([{ type: 'slides.go', n: stage.slide - 1 }]);
  };
  const keys = React.useRef({ next, back });
  React.useEffect(() => {
    keys.current = { next, back };
  });

  // What the lecturer can do to a slide's parts, to see how it looks.
  const slide = deck.slides[stage.slide - 1];
  const named = [...(slide?.parts ?? []), ...Object.keys(slide?.areas ?? {})];
  const notes = Object.values(stage.ink).flat().length;
  const pointer = stage.pointer[stage.slide];
  const marks = stage.marks[stage.slide] ?? {};

  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') keys.current.next();
      else if (e.key === 'ArrowLeft') keys.current.back();
    };
    addEventListener('keydown', onKey);
    return () => removeEventListener('keydown', onKey);
  }, []);

  return (
    <main className="ch-try">
      <div className="ch-try-bar">
        <button className="ch-button" onClick={back} disabled={stage.slide === 1 && at === 1}>
          Back
        </button>
        <button
          className="ch-button"
          onClick={next}
          disabled={stage.slide === deck.slides.length && at === last}
        >
          Next
        </button>
        <button
          className="ch-button"
          onClick={() =>
            send([{ type: 'slides.step', at, replay: true }, ...sound(stage.slide, at)])
          }
          disabled={at === 1}
        >
          Replay
        </button>
        <button className="ch-button" aria-pressed={half} onClick={() => setHalf(!half)}>
          Half width
        </button>
        <span>
          Slide {stage.slide} of {deck.slides.length}, step {at} of {last}
        </span>
      </div>
      {slide?.html ? (
        <div className="ch-try-bar">
          <span>Parts:</span>
          {named.length === 0 ? <span>none (data-part=&quot;name&quot;)</span> : null}
          {named.map((name) => (
            <span key={name} className="ch-try-part">
              <b>{name}</b>
              <button
                className="ch-button"
                aria-pressed={pointer === name}
                onClick={() => send([{ type: 'slides.point', name: pointer === name ? '' : name }])}
              >
                Point
              </button>
              <button
                className="ch-button"
                aria-pressed={!!marks[name]}
                onClick={() => {
                  const order = [undefined, 'box', 'highlight', 'underline', 'dim'] as const;
                  const then = order[(order.indexOf(marks[name]) + 1) % order.length];
                  send([{ type: 'slides.mark', name, style: then ?? 'clear' }]);
                }}
              >
                {marks[name] ?? 'Mark'}
              </button>
              <button
                className="ch-button"
                onClick={() =>
                  send([
                    {
                      type: 'slides.write',
                      id: `try${notes}`,
                      kind: 'text',
                      content: `A note beside ${name}`,
                      area: name,
                    },
                  ])
                }
              >
                Write
              </button>
            </span>
          ))}
          <button
            className="ch-button"
            onClick={() =>
              send([
                {
                  type: 'slides.write',
                  id: `try${notes}`,
                  kind: 'math',
                  content: 'E = mc^2',
                  area: 'slide',
                },
              ])
            }
          >
            Corner note
          </button>
        </div>
      ) : null}
      <div className="ch-try-stage" data-half={half ? '' : undefined}>
        <SlidesView stage={stage} />
        <SoundPlayer sound={stage.sound} />
      </div>
    </main>
  );
}
