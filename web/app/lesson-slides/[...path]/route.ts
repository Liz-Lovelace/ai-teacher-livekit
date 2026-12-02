// Serves designed slides from the lessons folders, each in a page that can do nothing
// but show it (`lib/slideFrame.ts`).

import { findLessonFile } from '@/lib/lessons';
import { plainParts } from '@/lib/serveFile';
import { slidePage } from '@/lib/slideFrame';
import { NextRequest } from 'next/server';
import { readFile, stat } from 'node:fs/promises';

const MOST_BYTES = 5_000_000;

export async function GET(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const parts = plainParts((await context.params).path, 2);
  const wanted = parts?.length === 2 && parts[1].toLowerCase().endsWith('.html');
  const file = parts && wanted ? await findLessonFile(...parts) : null;
  const info = file ? await stat(file).catch(() => null) : null;
  if (!file || !info?.isFile() || info.size > MOST_BYTES) {
    return new Response('Not found', { status: 404 });
  }
  // The address students use, which may not be the one this server sees itself at.
  const host = request.headers.get('x-forwarded-host') ?? request.headers.get('host') ?? '';
  const proto = request.headers.get('x-forwarded-proto') ?? request.nextUrl.protocol.slice(0, -1);
  const origin =
    /^[\w.:[\]-]+$/.test(host) && /^https?$/.test(proto)
      ? `${proto}://${host}`
      : request.nextUrl.origin;
  const html = (await readFile(file, 'utf8')).replace(/^﻿/, '');
  return slidePage(html, origin);
}
