import { type ReactNode, useState } from "react";

import { type Direction, pageOf, sortRows, type SortValue } from "@/lib/table";

const PAGE_SIZE = 10;
const ARROWS: Record<Direction, string> = { ascending: "↑", descending: "↓" };

export type Column<Row> = {
  id: string;
  label: string;
  className?: string;

  /** What the column sorts and filters on. */
  value: (row: Row) => SortValue;

  /** What it shows. */
  cell: (row: Row) => ReactNode;

  /** Adds a filter with these values. */
  options?: string[];
};

type Sort = { id: string; direction: Direction };

type Props<Row> = {
  rows: Row[];
  columns: Column<Row>[];
  initialSort: Sort;
};

/**
 * A table to sort, filter and page through.
 *
 *   rows -> filter -> sort -> cut into pages -> screen
 */
export function DataTable<Row extends { id: string | number }>({ rows, columns, initialSort }: Props<Row>) {
  const [sort, setSort] = useState(initialSort);
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [wantedPage, setWantedPage] = useState(0);

  // Calculated at each render, so a refresh keeps the sort, the filter and the page.
  const filtered = rows.filter((row) =>
    // "Tous" is not an option, nor is a value removed since: both let every row in.
    columns.every(({ id, value, options }) =>
      options?.includes(filters[id]) ? value(row) === filters[id] : true,
    ),
  );
  const sortColumn = columns.find((column) => column.id === sort.id) ?? columns[0];
  const sorted = sortRows(filtered, sortColumn.value, sort.direction);
  const { page, last, start, rows: visible } = pageOf(sorted, wantedPage, PAGE_SIZE);

  function sortBy(id: string) {
    const reverse = id === sort.id && sort.direction === "ascending";

    setSort({ id, direction: reverse ? "descending" : "ascending" });
    setWantedPage(0);
  }

  function filterBy(id: string, value: string) {
    setFilters({ ...filters, [id]: value });
    setWantedPage(0);
  }

  return (
    <>
      <div className="filters">
        {columns.map(
          ({ id, label, options }) =>
            options && (
              <label key={id} className="filter">
                {label}
                <select
                  value={filters[id] ?? ""}
                  onChange={(event) => filterBy(id, event.target.value)}
                >
                  <option value="">Tous</option>
                  {options.map((option) => (
                    <option key={option}>{option}</option>
                  ))}
                </select>
              </label>
            ),
        )}
      </div>

      <table>
        <thead>
          <tr>
            {columns.map(({ id, label, className }) => (
              <th
                key={id}
                className={className}
                aria-sort={id === sort.id ? sort.direction : undefined}
              >
                <button type="button" className="sort" onClick={() => sortBy(id)}>
                  {label} <span aria-hidden>{id === sort.id && ARROWS[sort.direction]}</span>
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {visible.map((row) => (
            <tr key={row.id}>
              {columns.map(({ id, className, cell }) => (
                <td key={id} className={className}>
                  {cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>

      <div className="pager">
        <p className="hint">
          {sorted.length === 0
            ? "Aucun résultat"
            : `${start + 1}–${start + visible.length} sur ${sorted.length}`}
        </p>
        {last > 0 && (
          <>
            <button
              type="button"
              className="small"
              aria-label="Page précédente"
              disabled={page === 0}
              onClick={() => setWantedPage(page - 1)}
            >
              ←
            </button>
            <button
              type="button"
              className="small"
              aria-label="Page suivante"
              disabled={page === last}
              onClick={() => setWantedPage(page + 1)}
            >
              →
            </button>
          </>
        )}
      </div>
    </>
  );
}
