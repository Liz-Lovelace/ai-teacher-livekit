'use client';

import * as React from 'react';
import type { SoundState } from './types';
import { SoundContext } from './VideoView';

/**
 * A sound the lecturer plays: a file from lesson prep, heard once by everyone who is
 * here when it starts. Someone who joins later does not hear it. It follows this
 * person's volume, and nothing is drawn.
 */
export function SoundPlayer({ sound }: { sound: SoundState }) {
  const loud = React.useContext(SoundContext);
  const player = React.useRef<HTMLAudioElement | null>(null);
  // The sounds started before this page was open are not played.
  const heard = React.useRef(sound.plays);

  React.useEffect(() => {
    if (sound.plays === heard.current && sound.src) return;
    heard.current = sound.plays;
    player.current?.pause();
    player.current = null;
    if (sound.fromSnapshot || !sound.src || !/^[a-z0-9-]+\/\w[\w.-]*$/i.test(sound.src)) return;
    const audio = new Audio(`/lesson-files/${sound.src}`);
    audio.volume = loud;
    player.current = audio;
    // A browser may refuse to play before this person has clicked anything. Then the
    // sound is missed: it is never worth interrupting the class for.
    audio.play().catch(() => {});
    // `loud` is read when a sound starts, and changes are followed below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sound.plays, sound.src, sound.fromSnapshot]);

  React.useEffect(() => {
    if (player.current) player.current.volume = loud;
  }, [loud]);

  React.useEffect(() => () => player.current?.pause(), []);
  return null;
}
