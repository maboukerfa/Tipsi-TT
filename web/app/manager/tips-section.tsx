import { useState } from "react";

import { type DayTip, type Shift } from "@/lib/api";
import { formatTime } from "@/lib/day";
import { formatCents } from "@/lib/money";

import { type Column, DataTable } from "./data-table";
import { SHIFT_LABELS } from "./shift-labels";
import { STATUS_LABELS } from "./status-labels";
import { TipHistory } from "./tip-history";

const SHIFT_COLUMN = "shift";

/** The time opens the tip's history. */
function timeColumn(open: (tip: DayTip) => void): Column<DayTip> {
  return {
    id: "time",
    label: "Heure",
    // Not the text shown: 00:30 comes after 23:00, the day ends at 05:00.
    value: (tip) => Date.parse(tip.created_at),
    cell: (tip) => (
      <button
        type="button"
        className="link"
        title="Voir l'historique"
        onClick={() => open(tip)}
      >
        {formatTime(tip.created_at)}
      </button>
    ),
  };
}

const COLUMNS: Column<DayTip>[] = [
  {
    id: SHIFT_COLUMN,
    label: "Service",
    className: "hidden-on-phone",
    value: (tip) => SHIFT_LABELS[tip.shift],
    cell: (tip) => SHIFT_LABELS[tip.shift],
    options: Object.values(SHIFT_LABELS),
  },
  {
    id: "status",
    label: "Statut",
    value: (tip) => STATUS_LABELS[tip.status],
    cell: (tip) => (
      <span className={`badge ${tip.status.toLowerCase()}`}>{STATUS_LABELS[tip.status]}</span>
    ),
    options: Object.values(STATUS_LABELS),
  },
  {
    id: "amount",
    label: "Montant",
    className: "amount",
    value: (tip) => tip.amount_cents,
    cell: (tip) => formatCents(tip.amount_cents),
  },
];

export function TipsSection({ tips, shifts }: { tips: DayTip[]; shifts: Shift[] }) {
  // Here, not in a row: a refresh can push the row to another page.
  const [openTip, setOpenTip] = useState<DayTip | null>(null);

  // With one shift a day, the column says nothing.
  const columns = [timeColumn(setOpenTip), ...COLUMNS].filter(
    (column) => column.id !== SHIFT_COLUMN || shifts.length > 1,
  );

  return (
    <section className="card tips">
      <h2>Pourboires reçus</h2>
      {tips.length === 0 ? (
        <p className="hint">Aucun pourboire ce jour-là.</p>
      ) : (
        <DataTable
          rows={tips}
          columns={columns}
          initialSort={{ id: "time", direction: "descending" }}
        />
      )}
      {openTip && <TipHistory tip={openTip} onClose={() => setOpenTip(null)} />}
    </section>
  );
}
