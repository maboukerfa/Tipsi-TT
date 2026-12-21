import { useEffect, useId, useRef, useState } from "react";

import { type DayTip, EventKind, getTipEvents, type TipEvent } from "@/lib/api";
import { formatTime, formatTimeWithSeconds } from "@/lib/day";
import { formatCents } from "@/lib/money";

import { Loading } from "./messages";
import { STATUS_LABELS } from "./status-labels";

const KIND_LABELS: Record<EventKind, string> = {
  [EventKind.Requested]: "Paiement demandé au prestataire",
  [EventKind.Unreachable]: "Prestataire injoignable",
  [EventKind.Unanswered]: "Sans réponse du prestataire : en attente",
  [EventKind.Webhook]: "Résultat reçu",
  [EventKind.Duplicate]: "Doublon ignoré",
  [EventKind.Conflict]: "Résultat contradictoire ignoré",
  [EventKind.Reconciled]: "Webhook manqué : résultat demandé au prestataire",
  [EventKind.Unknown]: "Inconnu du prestataire : refusé",
  [EventKind.Mismatch]: "Confirmé pour un autre montant : à vérifier",
};

/** Results that changed nothing: shown muted. */
const IGNORED = new Set([EventKind.Duplicate, EventKind.Conflict]);

type Props = { tip: DayTip; onClose: () => void };

/** One tip's events, oldest first, in a modal window. */
export function TipHistory({ tip, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [events, setEvents] = useState<TipEvent[] | null>(null);
  const [error, setError] = useState("");

  // Modal: above the page, with the focus inside. Escape closes it.
  useEffect(() => {
    const element = dialog.current;

    // Development runs effects twice: open it once.
    if (!element || element.open) {
      return;
    }
    element.showModal();
  }, []);

  // Asked once: open it again to see newer events.
  useEffect(() => {
    getTipEvents(tip.id).then(setEvents, () => setError("Historique indisponible."));
  }, [tip.id]);

  return (
    <dialog ref={dialog} className="card" aria-labelledby={titleId} onClose={onClose}>
      <h2 id={titleId}>Historique du pourboire</h2>
      <p className="hint">
        {formatCents(tip.amount_cents)} à {formatTime(tip.created_at)}
      </p>

      <EventList events={events} error={error} />

      <form method="dialog">
        <button>Fermer</button>
      </form>
    </dialog>
  );
}

function EventList({ events, error }: { events: TipEvent[] | null; error: string }) {
  if (!events) {
    return <Loading error={error} />;
  }
  if (events.length === 0) {
    return <p className="hint">Aucun événement.</p>;
  }

  return (
    <ol className="timeline">
      {/* Never reordered: the index is a stable key. */}
      {events.map((event, index) => (
        <li key={index} className={IGNORED.has(event.kind) ? "ignored" : undefined}>
          <time dateTime={event.at}>{formatTimeWithSeconds(event.at)}</time>
          <span>
            {KIND_LABELS[event.kind]}{" "}
            {event.outcome && (
              <span className={`badge ${event.outcome.toLowerCase()}`}>
                {STATUS_LABELS[event.outcome]}
              </span>
            )}
          </span>
        </li>
      ))}
    </ol>
  );
}
