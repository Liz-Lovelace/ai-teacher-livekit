// The sums behind the calculator. An expression is read by the small reader below and
// worked out: nothing a student types is run as code.
//
// It reads what a calculator's keys would write, and what people type instead:
// numbers (3, 0.5, 2e-3), + - * / ^, brackets, pi and e, ans (the last answer), and
// sin, cos, tan, asin, acos, atan, sqrt, abs, ln, log (base 10) and exp. Multiplying can
// be left out: 2pi, 3(4 + 1). Things side by side stay together, so 1/2pi is one over
// two pi. The lecturer's graphs read expressions the same way
// (agent/src/lecturer/script/figures.py).

type Token = { kind: 'num' | 'name' | 'op'; text: string };

export type CalcOptions = { degrees?: boolean; ans?: number };

const FUNCTIONS: Record<string, (x: number) => number> = {
  sin: Math.sin,
  cos: Math.cos,
  tan: Math.tan,
  asin: Math.asin,
  acos: Math.acos,
  atan: Math.atan,
  sqrt: Math.sqrt,
  abs: Math.abs,
  ln: Math.log,
  log: Math.log10,
  exp: Math.exp,
};
const ANGLE_IN = new Set(['sin', 'cos', 'tan']);
const ANGLE_OUT = new Set(['asin', 'acos', 'atan']);
const CONSTANTS: Record<string, number> = { pi: Math.PI, e: Math.E };
const NAMES = [...Object.keys(FUNCTIONS), 'pi', 'ans', 'e'].sort((a, b) => b.length - a.length);

export class CalcError extends Error {}

function tokens(text: string): Token[] {
  const out: Token[] = [];
  const tidy = text
    .replace(/[−–]/g, '-')
    .replace(/[×·]/g, '*')
    .replace(/÷/g, '/')
    .replace(/π/g, 'pi')
    .replace(/√/g, 'sqrt')
    .replace(/\*\*/g, '^')
    // A comma is taken out only where it sets off thousands: 1,000 and 12,345,678.
    .replace(/(?<![\d.,])\d{1,3}(?:,\d{3})+(?![\d,])/g, (number) => number.replace(/,/g, ''));
  // Any other comma may be a decimal comma (3,5), and guessing would give a wrong answer.
  if (tidy.includes(',')) throw new CalcError('Write decimals with a point: 3.5');
  const pattern = /\s*(?:((?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)|([A-Za-z]+)|(\S))/g;
  let m: RegExpExecArray | null;
  while ((m = pattern.exec(tidy))) {
    if (m[1]) out.push({ kind: 'num', text: m[1] });
    else if (m[2]) {
      let word = m[2].toLowerCase();
      while (word) {
        const name = NAMES.find((n) => word.startsWith(n));
        if (!name) throw new CalcError(`I do not know "${word}"`);
        out.push({ kind: 'name', text: name });
        word = word.slice(name.length);
      }
    } else if ('+-*/^()'.includes(m[3])) out.push({ kind: 'op', text: m[3] });
    else throw new CalcError(`"${m[3]}" cannot be used here`);
  }
  return out;
}

/** The value of what was typed. Throws CalcError, with words for the student, if it
 *  cannot be worked out. */
export function calculate(text: string, options: CalcOptions = {}): number {
  if (text.length > 300) throw new CalcError('That is too long');
  const list = tokens(text);
  if (list.length === 0) throw new CalcError('Nothing to work out');
  let at = 0;
  let depth = 0;
  const peek = () => list[at];
  const is = (op: string) => peek()?.kind === 'op' && peek().text === op;
  const toRadians = options.degrees ? Math.PI / 180 : 1;

  const sum = (): number => {
    let left = product();
    while (is('+') || is('-')) left = list[at++].text === '+' ? left + product() : left - product();
    return left;
  };
  const product = (): number => {
    let left = beside();
    while (is('*') || is('/')) {
      if (list[at++].text === '*') left *= beside();
      else {
        const by = beside();
        if (by === 0) throw new CalcError('That divides by zero');
        left /= by;
      }
    }
    return left;
  };
  // Things written side by side are multiplied, and stay together: 1/2pi is 1/(2pi).
  const beside = (): number => {
    let left = signed();
    while (peek() && (peek().kind !== 'op' || is('('))) {
      // 2pi and 3(4 + 1) are multiplying as it is written. Two numbers are not: 1 000
      // or 1.2.3 is a slip, and must not be answered as a product.
      if (peek().kind === 'num' && list[at - 1].kind === 'num')
        throw new CalcError(
          `I cannot read "${list[at - 1].text} ${peek().text}": is a sign missing?`,
        );
      left *= power();
    }
    return left;
  };
  const signed = (): number => {
    if (is('-')) {
      at++;
      return -signed();
    }
    if (is('+')) {
      at++;
      return signed();
    }
    return power();
  };
  const power = (): number => {
    const base = atom();
    if (!is('^')) return base;
    at++;
    return Math.pow(base, signed());
  };
  // sin, cos and tan without the crumbs of working in binary: sin(180 degrees) and
  // sin(pi) are 0, not 1.2e-16, and tan(90 degrees) has no answer, not 1.6e16. A value
  // is taken as zero only when the angle itself is not tiny (sin(1e-16) is 1e-16).
  const angle = (name: string, radians: number): number => {
    const zero = (value: number) => Math.abs(value) < 1e-15 && Math.abs(radians) > 1e-9;
    if (name === 'tan' && zero(Math.cos(radians))) throw new CalcError('tan has no answer there');
    const value = FUNCTIONS[name](radians);
    return zero(value) ? 0 : value;
  };
  const atom = (): number => {
    const token = list[at++];
    if (!token) throw new CalcError('It stops too soon');
    if (token.kind === 'num') return Number(token.text);
    if (token.kind === 'name') {
      if (token.text === 'ans') {
        if (options.ans === undefined) throw new CalcError('There is no answer yet to use');
        return options.ans;
      }
      if (token.text in CONSTANTS) return CONSTANTS[token.text];
      if (!is('(')) throw new CalcError(`${token.text} needs brackets: ${token.text}(...)`);
      const inside = atom();
      if (ANGLE_IN.has(token.text)) return angle(token.text, inside * toRadians);
      if (ANGLE_OUT.has(token.text)) return FUNCTIONS[token.text](inside) / toRadians;
      return FUNCTIONS[token.text](inside);
    }
    if (token.text === '(') {
      if (++depth > 40) throw new CalcError('Too many brackets');
      const inside = sum();
      if (!is(')')) throw new CalcError('A bracket is not closed');
      at++;
      depth--;
      return inside;
    }
    throw new CalcError(`I cannot read that at "${token.text}"`);
  };

  const value = sum();
  if (at < list.length) throw new CalcError(`I cannot read that at "${list[at].text}"`);
  if (Number.isNaN(value)) throw new CalcError('That has no answer');
  if (!Number.isFinite(value)) throw new CalcError('That is too large');
  return value;
}

/** A number as a calculator shows it: ten figures at most, with no rounding crumbs
 *  (0.1 + 0.2 is 0.3). */
export function shownNumber(value: number): string {
  if (value === 0) return '0';
  const size = Math.abs(value);
  if (size >= 1e12 || size < 1e-7) {
    return value
      .toExponential(6)
      .replace(/\.?0+e/, 'e')
      .replace('e+', 'e');
  }
  const short = Number(value.toPrecision(10));
  // A large number that ten figures cannot hold is shown with an exponent, so that it
  // is seen to be rounded: 123456789012 is not shown as 123456789000.
  if (size >= 1e10 && short !== value)
    return value
      .toExponential(9)
      .replace(/\.?0+e/, 'e')
      .replace('e+', 'e');
  return String(short);
}
