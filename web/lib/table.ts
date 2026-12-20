/** The values of the `aria-sort` attribute. */
export type Direction = "ascending" | "descending";

export type SortValue = number | string;

/** A sorted copy. Equal rows keep their order, in both directions. */
export function sortRows<Row>(
  rows: Row[],
  value: (row: Row) => SortValue,
  direction: Direction,
): Row[] {
  const sign = direction === "ascending" ? 1 : -1;
  return [...rows].sort((a, b) => sign * compare(value(a), value(b)));
}

function compare(a: SortValue, b: SortValue): number {
  if (typeof a === "number" && typeof b === "number") {
    return a - b;
  }

  return String(a).localeCompare(String(b), "fr");
}

/**
 * One page of rows. Pages count from 0.
 *
 * Past the end, gives the last page: a refresh can leave fewer rows.
 */
export function pageOf<Row>(rows: Row[], wanted: number, size: number) {
  const last = Math.max(0, Math.ceil(rows.length / size) - 1);
  const page = Math.min(wanted, last);
  const start = page * size;

  return { page, last, start, rows: rows.slice(start, start + size) };
}
