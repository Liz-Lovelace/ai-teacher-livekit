'use client';

import * as React from 'react';

/** Where a part of a slide is: x, y, width and height, as fractions of the slide. */
export type Box = [number, number, number, number];

/** The parts a slide's frame says it has, if the message is that and nothing else. */
function readParts(data: unknown): Record<string, Box> | null {
  const parts = (data as { parts?: unknown } | null)?.parts;
  if (!parts || typeof parts !== 'object' || Array.isArray(parts)) return null;
  const out: Record<string, Box> = Object.create(null);
  for (const [name, box] of Object.entries(parts).slice(0, 200)) {
    const ok =
      /^[A-Za-z][\w-]*$/.test(name) &&
      Array.isArray(box) &&
      box.length === 4 &&
      box.every((v) => typeof v === 'number' && Number.isFinite(v) && Math.abs(v) <= 4);
    if (ok) out[name] = box as Box;
  }
  return out;
}

/**
 * A slide designed as a whole, in HTML. It is drawn in a frame of its own that cannot
 * reach this page or the web, and where the only script that runs is ours
 * (`lib/slideFrame.ts`). It is told which step to show, and which of its parts are
 * dimmed; all it tells us is where its parts are.
 */
export function DesignedSlide({
  file,
  title,
  step,
  plays,
  still,
  dim,
  onParts,
}: {
  file: string;
  title: string;
  step: number;
  /** Goes up by one each time the change to this step is to be shown again. */
  plays: number;
  /** Steps are shown as they end up, with no movement. */
  still?: boolean;
  /** The parts that are marked `dim`. */
  dim?: string[];
  onParts?: (parts: Record<string, Box>) => void;
}) {
  const frame = React.useRef<HTMLIFrameElement>(null);
  // The frame opens at the step it is at now. After that it is told of each change.
  const [opened] = React.useState(step);
  const before = React.useRef({ step, plays });

  const tell = React.useCallback((message: { step: number; jump?: boolean; replay?: boolean }) => {
    // The frame has no origin of its own to name, and nothing here is private.
    frame.current?.contentWindow?.postMessage(message, '*');
  }, []);

  const dimmed = (dim ?? []).join(' ');
  React.useEffect(() => {
    frame.current?.contentWindow?.postMessage({ dim: dimmed ? dimmed.split(' ') : [] }, '*');
  }, [dimmed]);

  React.useEffect(() => {
    if (!onParts) return;
    const heard = (e: MessageEvent) => {
      if (e.source !== frame.current?.contentWindow) return;
      const parts = readParts(e.data);
      if (parts) onParts(parts);
    };
    window.addEventListener('message', heard);
    return () => window.removeEventListener('message', heard);
  }, [onParts]);

  React.useEffect(() => {
    const was = before.current;
    before.current = { step, plays };
    if (step === was.step && plays === was.plays) return;
    tell({ step, jump: still, replay: !still && plays !== was.plays });
  }, [step, plays, still, tell]);

  if (!/^[a-z0-9-]+\/\w[\w.-]*\.html$/i.test(file)) {
    return <div className="ch-pane-empty">This slide cannot be shown.</div>;
  }
  return (
    <iframe
      ref={frame}
      className="ch-slide-frame"
      title={title}
      src={`/lesson-slides/${file}#${opened}`}
      sandbox="allow-scripts"
      tabIndex={-1}
      // The step may have changed while it was loading.
      onLoad={() => {
        tell({ step: before.current.step, jump: true });
        frame.current?.contentWindow?.postMessage({ dim: dimmed ? dimmed.split(' ') : [] }, '*');
      }}
    />
  );
}
