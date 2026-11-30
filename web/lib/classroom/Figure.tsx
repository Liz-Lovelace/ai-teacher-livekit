'use client';

import katex from 'katex';
import * as React from 'react';
import type { FlowFigure, PlotFigure, TableFigure } from './types';

// Figures: graphs and tables. The lecturer sends them as data
// (agent/src/lecturer/script/figures.py), and they are drawn here, exactly. Nothing in
// a figure is run or fetched: a graph is numbers, and a table is text.

const W = 520;
const H = 320;
const LEFT = 46;
const RIGHT = 14;
const TOP = 12;
const BOTTOM = 28;

/** One colour for each curve. They read on a light page and on a dark one. */
const COLOURS = ['#2f6fe0', '#d0462f', '#1f9150', '#d98a1f', '#8a5bd6', '#0f9aa0'];

/** Round numbers to mark an axis with: about `wanted` of them between low and high. */
export function ticks(low: number, high: number, wanted = 6): number[] {
  const span = high - low;
  if (!(span > 0) || !Number.isFinite(span)) return [];
  const rough = span / wanted;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough) ?? 10 * power;
  const out: number[] = [];
  for (let n = Math.ceil(low / step); n * step <= high + step * 1e-9; n++) {
    out.push(Number((n * step).toPrecision(12)));
  }
  return out;
}

function label(value: number): string {
  if (value === 0) return '0';
  const size = Math.abs(value);
  if (size >= 1e5 || size < 1e-3) return value.toExponential(1).replace('e+', 'e');
  return String(Number(value.toPrecision(6)));
}

/** True if this is a graph the lecturer could have sent: the right shape, and numbers. */
export function isPlot(figure: unknown): figure is PlotFigure {
  const f = figure as PlotFigure | null;
  const pair = (r: unknown) =>
    Array.isArray(r) && r.length === 2 && r.every((n) => Number.isFinite(n)) && r[0] < r[1];
  return (
    !!f &&
    pair(f.x) &&
    pair(f.y) &&
    Array.isArray(f.curves) &&
    f.curves.every((curve) => !!curve && Array.isArray(curve.points)) &&
    Array.isArray(f.points) &&
    f.points.every((point) => !!point)
  );
}

export function isTable(figure: unknown): figure is TableFigure {
  const f = figure as TableFigure | null;
  return (
    !!f &&
    Array.isArray(f.rows) &&
    f.rows.length > 0 &&
    f.rows.every((row) => Array.isArray(row) && row.every((cell) => typeof cell === 'string'))
  );
}

export function isFlow(figure: unknown): figure is FlowFigure {
  const chart = (figure as FlowFigure | null)?.chart;
  return typeof chart === 'string' && chart.length > 0 && chart.length < 4000;
}

let charts = 0;

/**
 * A flowchart. The lecturer sends boxes and arrows as text, and the browser lays them
 * out, so that nothing sits on top of anything else. The library that does it is
 * loaded only when a class first shows one, and is told to trust nothing in the text
 * (no HTML in labels, no links, no clicks).
 */
export function Flowchart({ figure, alt }: { figure: FlowFigure; alt: string }) {
  const [svg, setSvg] = React.useState<string | null>(null);
  const [failed, setFailed] = React.useState(false);
  React.useEffect(() => {
    let gone = false;
    (async () => {
      try {
        const mermaid = (await import('mermaid')).default;
        const dark = window.matchMedia?.('(prefers-color-scheme: dark)').matches;
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: 'strict',
          theme: dark ? 'dark' : 'neutral',
          htmlLabels: false,
          suppressErrorRendering: true,
          flowchart: { htmlLabels: false, useMaxWidth: true },
          fontFamily: 'ui-sans-serif, system-ui, sans-serif',
        });
        const made = await mermaid.render(`ch-flow-${++charts}`, figure.chart);
        // The lecturer refuses a chart that could fetch or link anything
        // (parse_flowchart). If one came through all the same, it is not drawn.
        if (/<image|<foreignObject|<a[\s>]|url\(\s*["']?(?!#)/i.test(made.svg)) {
          throw new Error('not a plain chart');
        }
        if (!gone) setSvg(made.svg);
      } catch {
        if (!gone) setFailed(true);
      }
    })();
    return () => {
      gone = true;
    };
  }, [figure.chart]);

  if (failed) {
    // It could not be laid out: the words are still worth showing.
    return <pre className="ch-flow-plain">{figure.chart.split('\n').slice(1).join('\n')}</pre>;
  }
  if (svg === null) return <div className="ch-flow ch-flow-waiting" aria-label={alt} />;
  return (
    <div
      className="ch-flow"
      role="img"
      aria-label={alt}
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}

export function Plot({
  figure,
  drawMs,
  alt,
}: {
  figure: PlotFigure;
  drawMs?: number;
  alt: string;
}) {
  const clip = React.useId();
  const [x0, x1] = figure.x;
  const [y0, y1] = figure.y;
  const px = (x: number) => LEFT + ((x - x0) / (x1 - x0)) * (W - LEFT - RIGHT);
  const py = (y: number) => H - BOTTOM - ((y - y0) / (y1 - y0)) * (H - TOP - BOTTOM);
  // The axes go through zero where zero is on the graph, and along its edge where not.
  const axisY = py(Math.min(Math.max(0, y0), y1));
  const axisX = px(Math.min(Math.max(0, x0), x1));
  const named = figure.curves.length > 1;

  return (
    <figure className="ch-figure">
      <svg viewBox={`0 0 ${W} ${H}`} className="ch-plot" role="img" aria-label={alt}>
        <clipPath id={clip}>
          <rect x={LEFT} y={TOP} width={W - LEFT - RIGHT} height={H - TOP - BOTTOM} />
        </clipPath>
        {ticks(x0, x1).map((x) => (
          <g key={`x${x}`}>
            <line className="ch-plot-grid" x1={px(x)} x2={px(x)} y1={TOP} y2={H - BOTTOM} />
            <text className="ch-plot-number" x={px(x)} y={H - BOTTOM + 17} textAnchor="middle">
              {label(x)}
            </text>
          </g>
        ))}
        {ticks(y0, y1, 5).map((y) => (
          <g key={`y${y}`}>
            <line className="ch-plot-grid" x1={LEFT} x2={W - RIGHT} y1={py(y)} y2={py(y)} />
            <text className="ch-plot-number" x={LEFT - 7} y={py(y) + 4} textAnchor="end">
              {label(y)}
            </text>
          </g>
        ))}
        <line className="ch-plot-axis" x1={LEFT} x2={W - RIGHT} y1={axisY} y2={axisY} />
        <line className="ch-plot-axis" x1={axisX} x2={axisX} y1={TOP} y2={H - BOTTOM} />
        <g clipPath={`url(#${clip})`}>
          {figure.curves.map((curve, i) => (
            <path
              key={i}
              className={drawMs ? 'ch-plot-curve ch-plot-drawn' : 'ch-plot-curve'}
              style={drawMs ? { animationDuration: `${drawMs}ms` } : undefined}
              pathLength={1}
              stroke={COLOURS[i % COLOURS.length]}
              d={pathOf(curve.points, px, py)}
            />
          ))}
        </g>
        {figure.points.map((p, i) =>
          Number.isFinite(p.x) && Number.isFinite(p.y) ? (
            <g key={i}>
              <circle className="ch-plot-point" cx={px(p.x)} cy={py(p.y)} r={4.5} />
              {p.label ? (
                // The label keeps to the graph: left of a point near the right edge,
                // and under one near the top.
                <text
                  className="ch-plot-label"
                  x={px(p.x) + (px(p.x) > W - 110 ? -8 : 8)}
                  y={py(p.y) + (py(p.y) < TOP + 22 ? 20 : -8)}
                  textAnchor={px(p.x) > W - 110 ? 'end' : 'start'}
                >
                  {p.label}
                </text>
              ) : null}
            </g>
          ) : null,
        )}
      </svg>
      {named ? (
        <figcaption className="ch-plot-key">
          {figure.curves.map((curve, i) => (
            <span key={i}>
              <i style={{ background: COLOURS[i % COLOURS.length] }} />
              {curve.label}
            </span>
          ))}
        </figcaption>
      ) : null}
    </figure>
  );
}

/** A curve as an SVG path. A null in it is a break: the pen is lifted. */
function pathOf(
  points: ([number, number] | null)[],
  px: (x: number) => number,
  py: (y: number) => number,
): string {
  let d = '';
  let down = false;
  for (const p of points) {
    if (!p || !Number.isFinite(p[0]) || !Number.isFinite(p[1])) {
      down = false;
      continue;
    }
    d += `${down ? 'L' : 'M'}${px(p[0]).toFixed(1)} ${py(p[1]).toFixed(1)}`;
    down = true;
  }
  return d;
}

/** A cell written between dollar signs is maths. Anything else is plain text. */
function Cell({ text }: { text: string }) {
  const html = React.useMemo(() => {
    const maths = /^\$(.+)\$$/.exec(text);
    if (!maths) return null;
    try {
      return katex.renderToString(maths[1], { throwOnError: false, strict: 'ignore' });
    } catch {
      return null;
    }
  }, [text]);
  return html ? <span dangerouslySetInnerHTML={{ __html: html }} /> : <>{text}</>;
}

export function Table({ figure }: { figure: TableFigure }) {
  const [head, ...body] = figure.rows;
  return (
    <table className="ch-table">
      <thead>
        <tr>
          {head.map((cell, i) => (
            <th key={i}>
              <Cell text={cell} />
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {body.map((row, r) => (
          <tr key={r}>
            {row.map((cell, i) =>
              i === 0 ? (
                <th key={i} scope="row">
                  <Cell text={cell} />
                </th>
              ) : (
                <td key={i}>
                  <Cell text={cell} />
                </td>
              ),
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
