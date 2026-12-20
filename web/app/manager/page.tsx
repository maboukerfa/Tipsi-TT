"use client";

import Link from "next/link";
import { useCallback } from "react";

import { getDay } from "@/lib/api";
import { formatCents } from "@/lib/money";

import { useChosenDay } from "./context";
import { DayPicker } from "./day-picker";
import { HistorySection } from "./history-section";
import { KeyFigures } from "./key-figures";
import { ErrorMessage, Loading } from "./messages";
import { SharesSection } from "./shares-section";
import { SHIFT_LABELS } from "./shift-labels";
import { TipsSection } from "./tips-section";
import { useLive } from "./use-live";

/** Read only: everything that changes data is in the team tab. */
export default function StatsPage() {
  const { day: chosenDay, setDay } = useChosenDay();
  const { data: summary, error } = useLive(useCallback(() => getDay(chosenDay), [chosenDay]));

  if (!summary) {
    return <Loading error={error} />;
  }

  const { day, today, shifts, stats, tips } = summary;
  const unallocated = shifts.filter((pot) => pot.unallocated_cents > 0);

  return (
    <>
      <DayPicker
        day={day}
        today={today}
        onChoose={(chosen) => setDay(chosen === today ? null : chosen)}
      />

      <ErrorMessage text={error} />
      {unallocated.map((pot) => (
        <p key={pot.shift} role="status" className="warning">
          {shifts.length > 1 && `${SHIFT_LABELS[pot.shift]} : `}
          {formatCents(pot.unallocated_cents)} non répartis.{" "}
          <Link href="/manager/team/planning">Compléter le planning</Link>
        </p>
      ))}

      <KeyFigures summary={summary} />

      <div className="columns">
        <div className="column">
          <SharesSection stats={stats} shifts={shifts} />
          <HistorySection stats={stats} today={today} />
        </div>
        <div className="column">
          {/* A new day starts on the first page. */}
          <TipsSection key={day} tips={tips} shifts={shifts.map((pot) => pot.shift)} />
        </div>
      </div>
    </>
  );
}
