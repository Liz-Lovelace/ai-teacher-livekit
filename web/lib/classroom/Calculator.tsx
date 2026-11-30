'use client';

import * as React from 'react';
import { CalcError, calculate, shownNumber } from './calc';

// A calculator a student can open over the corner of the class. It is this student's
// own: nothing typed in it is sent anywhere, to the lecturer or to anyone else.

type Line = { id: number; asked: string; answer: string; value?: number };

const KEYS = [
  ['7', '8', '9', '/', 'sqrt('],
  ['4', '5', '6', '*', '^'],
  ['1', '2', '3', '-', '('],
  ['0', '.', 'pi', '+', ')'],
];
const MORE = ['sin(', 'cos(', 'tan(', 'ln(', 'log(', 'e', 'ans'];
const SHOWN: Record<string, string> = { '*': '×', '/': '÷', '-': '−', pi: 'π' };

export function Calculator({ onClose }: { onClose: () => void }) {
  const [typed, setTyped] = React.useState('');
  const [lines, setLines] = React.useState<Line[]>([]);
  const [degrees, setDegrees] = React.useState(true);
  const input = React.useRef<HTMLInputElement>(null);
  const list = React.useRef<HTMLOListElement>(null);
  const count = React.useRef(0);
  const last = [...lines].reverse().find((line) => line.value !== undefined)?.value;

  React.useEffect(() => {
    input.current?.focus();
  }, []);
  React.useLayoutEffect(() => {
    if (list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [lines.length]);

  const work = () => {
    const asked = typed.trim();
    if (!asked) return;
    let line: Line;
    try {
      const value = calculate(asked, { degrees, ans: last });
      line = { id: ++count.current, asked, answer: shownNumber(value), value };
    } catch (e) {
      line = {
        id: ++count.current,
        asked,
        answer: e instanceof CalcError ? e.message : 'I cannot work that out',
      };
    }
    setLines((before) => [...before.slice(-49), line]);
    if (line.value !== undefined) setTyped('');
  };

  const press = (key: string) => {
    setTyped((before) => before + key);
    input.current?.focus();
  };

  return (
    <aside className="ch-calc" aria-label="Calculator">
      <div className="ch-calc-top">
        <strong>Calculator</strong>
        <button
          className="ch-button"
          aria-pressed={degrees}
          title="Whether sin, cos and tan take degrees or radians"
          onClick={() => setDegrees(!degrees)}
        >
          {degrees ? 'Degrees' : 'Radians'}
        </button>
        <button className="ch-button" onClick={onClose} aria-label="Close the calculator">
          Close
        </button>
      </div>
      <ol ref={list} className="ch-calc-lines" aria-live="polite">
        {lines.map((line) => (
          <li key={line.id}>
            <span className="ch-calc-asked">{line.asked}</span>
            {line.value !== undefined ? (
              <button
                className="ch-calc-answer"
                title="Use this answer"
                onClick={() => press(line.answer)}
              >
                = {line.answer}
              </button>
            ) : (
              <span className="ch-calc-wrong">{line.answer}</span>
            )}
          </li>
        ))}
      </ol>
      <form
        className="ch-calc-entry"
        onSubmit={(e) => {
          e.preventDefault();
          work();
        }}
      >
        <input
          ref={input}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          aria-label="A sum to work out"
          placeholder="Type a sum, then Enter"
          autoComplete="off"
          spellCheck={false}
          maxLength={300}
        />
        <button className="ch-button ch-button-main" type="submit">
          =
        </button>
      </form>
      <div className="ch-calc-keys">
        {KEYS.flat().map((key) => (
          <button key={key} type="button" className="ch-button" onClick={() => press(key)}>
            {SHOWN[key] ?? (key.length > 1 ? key.replace('(', '') : key)}
          </button>
        ))}
      </div>
      <div className="ch-calc-more">
        {MORE.map((key) => (
          <button key={key} type="button" className="ch-button" onClick={() => press(key)}>
            {key.replace('(', '')}
          </button>
        ))}
        <button type="button" className="ch-button" onClick={() => setTyped(typed.slice(0, -1))}>
          Back
        </button>
        <button type="button" className="ch-button" onClick={() => setTyped('')}>
          Clear
        </button>
      </div>
    </aside>
  );
}
