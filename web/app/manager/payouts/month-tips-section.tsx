import { type MarkedTip, type Payout, TipMark } from "@/lib/api";
import { formatDay, formatTime } from "@/lib/day";
import { formatCents } from "@/lib/money";

import { type Column, DataTable } from "../data-table";
import { SHIFT_LABELS } from "../shift-labels";

const MARK_LABELS: Record<TipMark, string> = {
  [TipMark.Paid]: "Versé",
  [TipMark.Partly]: "En partie",
  [TipMark.Due]: "À verser",
  [TipMark.Late]: "Hors versement",
};

type Props = { tips: MarkedTip[]; payouts: Payout[] };

/** Every tip of a paid month, and who got their share of it. */
export function MonthTipsSection({ tips, payouts }: Props) {
  const nameOf = (memberId: number) =>
    payouts.find((payout) => payout.member === memberId)?.name ?? "";

  const columns: Column<MarkedTip>[] = [
    {
      id: "time",
      label: "Date",
      value: (tip) => Date.parse(tip.created_at),
      cell: (tip) => (
        <>
          {formatDay(tip.day)} <span className="hint">{formatTime(tip.created_at)}</span>
        </>
      ),
    },
    {
      id: "shift",
      label: "Service",
      className: "hidden-on-phone",
      value: (tip) => SHIFT_LABELS[tip.shift],
      cell: (tip) => SHIFT_LABELS[tip.shift],
    },
    {
      id: "people",
      label: "Équipe",
      value: (tip) => tip.paid_to.length,
      cell: (tip) =>
        tip.mark === TipMark.Late ? (
          "Personne"
        ) : (
          <ul className="people">
            {tip.paid_to.map((memberId) => (
              <li key={memberId} className="paid">
                <span aria-hidden>✓</span> {nameOf(memberId)}
              </li>
            ))}
            {tip.owed_to.map((memberId) => (
              <li key={memberId}>
                {nameOf(memberId)} <span className="hidden">: pas encore</span>
              </li>
            ))}
          </ul>
        ),
    },
    {
      id: "mark",
      label: "État",
      className: "hidden-on-phone",
      value: (tip) => MARK_LABELS[tip.mark],
      cell: (tip) => (
        <span className={`badge ${tip.mark.toLowerCase()}`}>{MARK_LABELS[tip.mark]}</span>
      ),
      options: Object.values(MARK_LABELS),
    },
    {
      id: "amount",
      label: "Montant",
      className: "amount",
      value: (tip) => tip.amount_cents,
      cell: (tip) => formatCents(tip.amount_cents),
    },
  ];

  return (
    <section className="card month-tips">
      <h2>Pourboires du mois</h2>
      <p className="hint">✓ = la personne a reçu sa part de ce pourboire.</p>
      <DataTable
        rows={tips}
        columns={columns}
        initialSort={{ id: "time", direction: "descending" }}
      />
    </section>
  );
}
