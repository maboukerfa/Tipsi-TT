"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { getPayouts, type MonthPayouts, MonthState } from "@/lib/api";
import { addMonths, formatDay, formatWholeMonth } from "@/lib/day";
import { formatCents } from "@/lib/money";

import { ErrorMessage, Loading } from "../messages";
import { SHIFT_LABELS } from "../shift-labels";
import { useLive } from "../use-live";
import { MonthTipsSection } from "./month-tips-section";
import { PayoutsSection } from "./payouts-section";

export default function PayoutsPage() {
  // null = the last month that is over.
  const [chosenMonth, setChosenMonth] = useState<string | null>(null);
  const { data, error, change } = useLive(
    useCallback(() => getPayouts(chosenMonth), [chosenMonth]),
  );

  if (!data) {
    return <Loading error={error} />;
  }

  return (
    <>
      <div className="day month">
        <button
          type="button"
          className="small"
          aria-label="Mois précédent"
          onClick={() => setChosenMonth(addMonths(data.month, -1))}
        >
          ←
        </button>
        <h2>{formatWholeMonth(data.month)}</h2>
        <button
          type="button"
          className="small"
          aria-label="Mois suivant"
          disabled={data.state === MonthState.Running}
          onClick={() => setChosenMonth(addMonths(data.month, 1))}
        >
          →
        </button>
      </div>

      <ErrorMessage text={error} />
      <Warnings data={data} onChoose={setChosenMonth} />

      {/* Another month must not keep a half-confirmed click, nor the page of the table. */}
      <div key={data.month} className="columns">
        <div className="column">
          <PayoutsSection data={data} change={change} />
        </div>
        <div className="column">
          {data.tips.length > 0 && <MonthTipsSection tips={data.tips} payouts={data.payouts} />}
        </div>
      </div>
    </>
  );
}

function Warnings({ data, onChoose }: { data: MonthPayouts; onChoose: (month: string) => void }) {
  const missing = data.unstaffed.map(({ day, shift }) => `${formatDay(day)} (${SHIFT_LABELS[shift]})`);

  return (
    <>
      {/* The page opens on the last month only: an older one is easy to forget. */}
      {data.unpaid_months.length > 0 && (
        <div role="status" className="warning">
          Vous avez encore ces mois non versés&nbsp;:
          <ul>
            {data.unpaid_months.map((month) => (
              <li key={month}>
                <button type="button" className="link" onClick={() => onChoose(month)}>
                  {formatWholeMonth(month)}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {missing.length > 0 && (
        <p role="status" className="warning">
          Des pourboires n&apos;ont personne à qui aller : {missing.join(", ")}.{" "}
          <Link href="/manager/team/planning">Compléter le planning</Link>
        </p>
      )}
      {/* In a running month, pending tips are normal. */}
      {data.state === MonthState.Open && data.pending_tips > 0 && (
        <p role="status" className="warning">
          {data.pending_tips} pourboire{data.pending_tips > 1 ? "s" : ""} encore en attente : le mois
          ne peut pas être versé avant leur règlement.
        </p>
      )}
      {data.late_cents > 0 && (
        <p role="status" className="warning">
          {formatCents(data.late_cents)} confirmés après le versement : à répartir vous-même.
        </p>
      )}
    </>
  );
}
