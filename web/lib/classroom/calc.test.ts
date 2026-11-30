// The calculator's sums.

import { describe, expect, it } from 'vitest';
import { CalcError, calculate, shownNumber } from './calc';

describe('the calculator', () => {
  it('works out what is typed, in the usual order', () => {
    const cases: [string, number][] = [
      ['1 + 2 * 3', 7],
      ['(1 + 2) * 3', 9],
      ['2^3^2', 512],
      ['-3^2', -9],
      ['2^-1', 0.5],
      ['10 - 4 - 3', 3],
      ['8 / 4 / 2', 1],
      ['2pi', 2 * Math.PI],
      ['1/2pi', 1 / (2 * Math.PI)],
      ['3(4 + 1)', 15],
      ['(1 + 1)(2 + 1)', 6],
      ['sqrt(16) + abs(-3)', 7],
      ['ln(e) + log(1000)', 4],
      ['2e3', 2000],
      ['2e^0', 2],
      ['0.5 * 1000e-6 * 200^2', 20],
      ['1,000 * 2', 2000],
    ];
    for (const [text, value] of cases) expect(calculate(text), text).toBeCloseTo(value, 9);
  });

  it('reads the signs a calculator shows as well as the ones on a keyboard', () => {
    expect(calculate('6 × 7')).toBe(42);
    expect(calculate('9 ÷ 3 − 1')).toBe(2);
    expect(calculate('2π')).toBeCloseTo(2 * Math.PI);
    expect(calculate('√(81)')).toBe(9);
    expect(calculate('2**10')).toBe(1024);
  });

  it('takes angles in degrees or radians, as it is set', () => {
    expect(calculate('sin(30)', { degrees: true })).toBeCloseTo(0.5);
    expect(calculate('sin(pi/6)')).toBeCloseTo(0.5);
    expect(calculate('asin(0.5)', { degrees: true })).toBeCloseTo(30);
    expect(calculate('atan(1)')).toBeCloseTo(Math.PI / 4);
  });

  it('can use the last answer', () => {
    expect(calculate('ans * 2', { ans: 21 })).toBe(42);
    expect(() => calculate('ans + 1')).toThrow(CalcError);
  });

  it('says what is wrong, and never runs what is typed', () => {
    const bad = [
      '',
      '2 +',
      '(1 + 2',
      '1 + 2)',
      '1 / 0',
      'sqrt(-1)',
      'sin 30',
      'hello',
      'alert(1)',
      'constructor',
      '1; 2',
      '10^400',
      '('.repeat(60) + '1' + ')'.repeat(60),
      '1'.repeat(400),
      '2 = 2',
    ];
    for (const text of bad) expect(() => calculate(text), text).toThrow(CalcError);
  });

  it('shows numbers without rounding crumbs', () => {
    expect(shownNumber(calculate('0.1 + 0.2'))).toBe('0.3');
    expect(shownNumber(calculate('1/3'))).toBe('0.3333333333');
    expect(shownNumber(20)).toBe('20');
    expect(shownNumber(0)).toBe('0');
    expect(shownNumber(6.02e23)).toBe('6.02e23');
    expect(shownNumber(1.5e-9)).toBe('1.5e-9');
    expect(shownNumber(-0.5)).toBe('-0.5');
  });
});
