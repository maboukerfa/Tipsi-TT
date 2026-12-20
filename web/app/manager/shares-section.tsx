import { useState } from "react";

import type { ShiftPot, Stats } from "@/lib/api";
import { formatDay } from "@/lib/day";
import { formatCents } from "@/lib/money";

import { type Choice, PeriodChoice } from "./period-choice";
import { SHIFT_LABELS } from "./shift-labels";

type Period = "day" | "week" | "month" | "year";

const PERIODS: Choice<Period>[] = [
  { value: "day", label: "Jour" },
  { value: "week", label: "Semaine" },
  { value: "month", label: "Mois" },
  { value: "year", label: "Année" },
];

/** What each person gets on the day or over a period, highest first. */
export function SharesSection({ stats, shifts }: { stats: Stats; shifts: ShiftPot[] }) {
  const [period, setPeriod] = useState<Period>("day");
  const total = stats[period];

  // A day shows who was there on each shift. Longer periods count the shifts.
  const oneDay = period === "day";
  const labelColumns = 1 + (oneDay ? shifts.length : 1);
  const labelOf = (pot: ShiftPot) => (shifts.length > 1 ? SHIFT_LABELS[pot.shift] : "Présent");

  return (
    <section className="card">
      <h2>Parts par personne</h2>
      <PeriodChoice label="Période" choices={PERIODS} value={period} onChange={setPeriod} />
      <p className="hint">
        {oneDay
          ? `Le ${formatDay(total.first)}`
          : `Du ${formatDay(total.first)} au ${formatDay(total.last)}`}
      </p>

      <table>
        <thead>
          <tr>
            <th>Nom</th>
            {oneDay ? (
              shifts.map((pot) => (
                <th key={pot.shift} className="box">
                  {labelOf(pot)}
                </th>
              ))
            ) : (
              <th className="amount">Services</th>
            )}
            <th className="amount">Part</th>
          </tr>
        </thead>
        <tbody>
          {total.members.map((member) => (
            <tr key={member.id}>
              <td>
                {member.name}
                {!member.active && <span className="hint"> (archivé)</span>}
              </td>
              {oneDay ? (
                shifts.map((pot) => (
                  <td key={pot.shift} className="box">
                    {/* Locked: presence is changed in the planning. */}
                    <input
                      type="checkbox"
                      aria-label={`${member.name}, ${labelOf(pot)}`}
                      checked={pot.present.includes(member.id)}
                      disabled
                      readOnly
                    />
                  </td>
                ))
              ) : (
                <td className="amount">{member.shifts}</td>
              )}
              <td className="amount">{formatCents(member.share_cents)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          {total.unallocated_cents > 0 && (
            <tr>
              <td colSpan={labelColumns}>Non réparti</td>
              <td className="amount">{formatCents(total.unallocated_cents)}</td>
            </tr>
          )}
          <tr>
            <th colSpan={labelColumns}>Total</th>
            <td className="amount">
              <strong>{formatCents(total.pot_cents)}</strong>
            </td>
          </tr>
        </tfoot>
      </table>
    </section>
  );
}
