// Where lessons are. Server side only.
//
// Nothing here names a lesson. A lesson is `<course>/<lesson>`, found in the lessons
// folders: `lessons/` at the top of the repo, or the folders listed in CH_LESSONS_DIR
// (several are separated by `:`, or `;` on Windows, and the first that has the file
// wins). The lecturer looks in the same places (`agent/src/lecturer/script/lesson.py`).

import { readdir, readFile, realpath } from 'node:fs/promises';
import path from 'node:path';

export const LESSONS_DIRS: string[] = (
  process.env.CH_LESSONS_DIR || path.join(process.cwd(), '..', 'lessons')
)
  .split(path.delimiter)
  .filter(Boolean)
  .map((dir) => path.resolve(dir));

/** The full path of a file in a lessons folder, or null if no folder has it. */
export async function findLessonFile(...parts: string[]): Promise<string | null> {
  for (const dir of LESSONS_DIRS) {
    const file = path.resolve(dir, ...parts);
    // Never outside the folder, whatever the parts are.
    if (!file.startsWith(dir + path.sep)) continue;
    try {
      const [root, actual] = await Promise.all([realpath(dir), realpath(file)]);
      if (actual.startsWith(root + path.sep)) return actual;
    } catch {
      // This lesson folder has no such file.
    }
  }
  return null;
}

export type LessonListing = {
  /** `<course>/<lesson>` */
  name: string;
  title: string;
  /** From the script's header, or 0 if it does not say. */
  minutes: number;
  /** The script has `part:` lines, which the live teacher needs. */
  parts: boolean;
  /** There is a script to read. Without one the lesson is its notes, taught live only. */
  scripted: boolean;
};

/** The header of a script, or of notes taught without one: its `key: value` lines. */
function headerOf(text: string): string {
  // Without the mark some editors put first in a file, which is not part of the text.
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/);
  if (lines[0]?.trim() !== '---') return '';
  const end = lines.findIndex((line, i) => i > 0 && line.trim() === '---');
  return end < 0 ? '' : lines.slice(1, end).join('\n');
}

/** True if there is a lesson of this name: a script, or notes that begin with a header.
 *  The lecturer has the same rule (`is_lesson` in agent/src/lecturer/script/lesson.py). */
export async function lessonExists(lesson: string): Promise<boolean> {
  if ((await findLessonFile(`${lesson}.seg`)) !== null) return true;
  const notes = await findLessonFile(`${lesson}.notes.md`);
  if (notes === null) return false;
  // A header that is opened and closed: with less, the lecturer could not read it,
  // and the room would wait for a lecturer for ever.
  return headerOf(await readFile(notes, 'utf8').catch(() => '')) !== '';
}

const PLAIN = /^[a-z0-9-]+$/;

/** Every lesson script in the lessons folders. For the development index. */
export async function listLessons(): Promise<LessonListing[]> {
  const found = new Map<string, LessonListing>();
  for (const dir of LESSONS_DIRS) {
    for (const course of await readdir(dir, { withFileTypes: true }).catch(() => [])) {
      if (!course.isDirectory() || !PLAIN.test(course.name)) continue;
      for (const file of await readdir(path.join(dir, course.name)).catch(() => [])) {
        // A script, or notes with a header and no script beside them.
        const scripted = file.endsWith('.seg');
        const lesson = scripted
          ? file.slice(0, -4)
          : file.endsWith('.notes.md')
            ? file.slice(0, -9)
            : '';
        const name = `${course.name}/${lesson}`;
        if (!PLAIN.test(lesson)) continue;
        if (found.has(name) && (!scripted || found.get(name)!.scripted)) continue;
        const text = await readFile(path.join(dir, course.name, file), 'utf8').catch(() => '');
        const head = headerOf(text);
        if (!scripted && !head) continue; // notes that go with a script, or with nothing
        const field = (key: string) =>
          new RegExp(`^${key}:\\s*(.+)$`, 'm').exec(head)?.[1].trim() ?? '';
        found.set(name, {
          name,
          title: field('title') || name,
          minutes: Number(field('minutes')) || 0,
          parts: scripted ? /^\s*part:/m.test(text) : true,
          scripted,
        });
      }
    }
  }
  return [...found.values()].sort((a, b) => a.name.localeCompare(b.name));
}

/** Every deck of slides in the lessons folders, as `<course>/<deck>`. For the
 *  development index. */
export async function listDecks(): Promise<string[]> {
  const found = new Set<string>();
  for (const dir of LESSONS_DIRS) {
    for (const course of await readdir(dir, { withFileTypes: true }).catch(() => [])) {
      if (!course.isDirectory() || !PLAIN.test(course.name)) continue;
      for (const file of await readdir(path.join(dir, course.name)).catch(() => [])) {
        const deck = file.endsWith('.deck') ? file.slice(0, -5) : '';
        if (PLAIN.test(deck)) found.add(`${course.name}/${deck}`);
      }
    }
  }
  return [...found].sort();
}
