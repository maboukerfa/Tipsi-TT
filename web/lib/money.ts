// Amounts are whole cents everywhere. Euros exist only on screen.

// To warn the customer early. The API has the final say.
export const MIN_CENTS = 100;
export const MAX_CENTS = 50_000;

const CENTS_PER_EURO = 100;
const TYPED_EUROS = /^(\d{1,6})(?:[.,](\d{1,2}))?$/;

/** "12,50" -> 1250. Null if it is not an amount, like "abc" or "12,505". */
export function parseEuros(text: string): number | null {
  const match = TYPED_EUROS.exec(text.trim());
  if (!match) {
    return null;
  }

  // Two whole numbers, never 19.99 * 100: that gives 1998.9999999999998.
  const [, euros, cents = ""] = match;
  return Number(euros) * CENTS_PER_EURO + Number(cents.padEnd(2, "0"));
}

/** 1250 -> "12,50 €" */
export function formatCents(cents: number): string {
  const rest = cents % CENTS_PER_EURO;
  return `${wholeEuros(cents)},${String(rest).padStart(2, "0")}\u00a0€`;
}

/** 2000 -> "20 €". Only for round amounts, like the steps of an axis. */
export function formatEuros(cents: number): string {
  return `${wholeEuros(cents)}\u00a0€`;
}

function wholeEuros(cents: number): string {
  return ((cents - (cents % CENTS_PER_EURO)) / CENTS_PER_EURO).toLocaleString("fr-FR");
}
