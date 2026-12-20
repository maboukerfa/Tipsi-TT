const CENTS_PER_EURO = 100;
const MAX_STEPS = 4;

/**
 * Round values for the vertical axis, in cents, always from 0.
 *
 * 7300 -> 0, 20 €, 40 €, 60 €, 80 €
 */
export function axisTicks(maxCents: number): number[] {
  let step = CENTS_PER_EURO;

  // 1, 2, 5, 10, 20, 50… euros, until four steps are enough.
  for (let i = 0; step * MAX_STEPS < maxCents; i++) {
    step = [2, 5, 10][i % 3] * CENTS_PER_EURO * 10 ** Math.floor(i / 3);
  }

  const ticks = [0];
  while (ticks.length < 2 || ticks[ticks.length - 1] < maxCents) {
    ticks.push(ticks.length * step);
  }

  return ticks;
}
