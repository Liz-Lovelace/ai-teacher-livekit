import { execFile } from 'node:child_process';
import path from 'node:path';
import { promisify } from 'node:util';
import { notFound } from 'next/navigation';
import { findLessonFile, LESSONS_DIRS } from '@/lib/lessons';
import { OPEN_ROOMS } from '@/lib/schedule';
import { TrySlides } from './TrySlides';

// Development only: look through a deck by hand, with no class and no model.
export const dynamic = 'force-dynamic';

export default async function Page({
  params,
}: {
  params: Promise<{ course: string; deck: string }>;
}) {
  const { course, deck } = await params;
  const plain = /^[a-z0-9-]+$/;
  if (!OPEN_ROOMS || !plain.test(course) || !plain.test(deck)) notFound();
  if (!(await findLessonFile(course, `${deck}.deck`))) notFound();
  // The lecturer's own reader, so that what is shown here is what a class is sent.
  const read = await promisify(execFile)(
    process.env.CH_DECK_PYTHON || 'uv',
    [
      ...(process.env.CH_DECK_PYTHON ? [] : ['run', '--no-sync', 'python']),
      '-m',
      'lecturer.script.deck',
      `${course}/${deck}`,
    ],
    {
      cwd: path.join(process.cwd(), '..', 'agent'),
      env: {
        ...process.env,
        PYTHONPATH: path.resolve('..', 'agent', 'src'),
        CH_LESSONS_DIR: LESSONS_DIRS.join(path.delimiter),
      },
      maxBuffer: 10_000_000,
    },
  ).catch((error: { stderr?: string }) => ({ stdout: '', stderr: error.stderr ?? '' }));
  if (!read.stdout) {
    const why = read.stderr.trim().split('\n').pop();
    return (
      <main className="ch-join">
        <p>These slides could not be read. {why}</p>
      </main>
    );
  }
  return <TrySlides deck={JSON.parse(read.stdout)} />;
}
