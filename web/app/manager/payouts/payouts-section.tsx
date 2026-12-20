import Link from "next/link";
import { useState } from "react";

import { type MonthPayouts, MonthState, type Payout, payMonth, PayoutStatus } from "@/lib/api";
import { formatCents } from "@/lib/money";

const STATUS_LABELS: Record<PayoutStatus, string> = {
  [PayoutStatus.Due]: "À verser",
  [PayoutStatus.Pending]: "En attente",
  [PayoutStatus.Confirmed]: "Versé",
  [PayoutStatus.Refused]: "Refusé",
};

type Props = {
  data: MonthPayouts;
  change: (action: () => Promise<void>) => Promise<void>;
};

/** Who gets what for the month, and the button to pay them. */
export function PayoutsSection({ data, change }: Props) {
  const { month, state, pot_cents, paid_cents, payouts } = data;

  if (payouts.length === 0) {
    return <p className="hint">Rien à verser ce mois-là.</p>;
  }

  return (
    <section className="card payouts">
      <h2>Versements à l&apos;équipe</h2>
      <p className="hint">
        Reçu {formatCents(pot_cents)} · Versé {formatCents(paid_cents)} · Reste{" "}
        {formatCents(pot_cents - paid_cents)}
      </p>

      <table>
        <thead>
          <tr>
            <th>Nom</th>
            <th className="hidden-on-phone">Compte</th>
            <th>Statut</th>
            <th className="amount">Montant</th>
          </tr>
        </thead>
        <tbody>
          {payouts.map((payout) => (
            <tr key={payout.member}>
              <td>{payout.name}</td>
              <td className="hidden-on-phone">
                {payout.account_end ? `•••• ${payout.account_end}` : "–"}
              </td>
              <td>
                <StatusBadge payout={payout} />
              </td>
              <td className="amount">{formatCents(payout.amount_cents)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {payouts.some((payout) => !payout.account_end) && (
        <p className="hint">
          Sans IBAN, une personne ne peut pas être payée.{" "}
          <Link href="/manager/team">Compléter l&apos;équipe</Link>
        </p>
      )}

      {state === MonthState.Running ? (
        <p className="hint">Mois en cours : montants provisoires, à verser une fois le mois fini.</p>
      ) : (
        <PayButton data={data} onPay={() => change(() => payMonth(month))} />
      )}
    </section>
  );
}

function StatusBadge({ payout }: { payout: Payout }) {
  if (payout.status === PayoutStatus.Due && !payout.account_end) {
    return <span className="badge refused">IBAN manquant</span>;
  }

  return (
    <span className={`badge ${payout.status.toLowerCase()}`}>{STATUS_LABELS[payout.status]}</span>
  );
}

type PayButtonProps = { data: MonthPayouts; onPay: () => Promise<void> };

function PayButton({ data, onPay }: PayButtonProps) {
  // Paying has no undo, so the first time takes two clicks.
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);

  const payable = data.payouts.filter(
    (payout) => payout.account_end && payout.status !== PayoutStatus.Confirmed,
  );
  const cents = payable.reduce((total, payout) => total + payout.amount_cents, 0);
  const isFirst = data.state === MonthState.Open;

  if (payable.length === 0) {
    return null;
  }

  async function pay() {
    if (isFirst && !confirming) {
      setConfirming(true);
      return;
    }

    setConfirming(false);
    setSending(true);
    await onPay();
    setSending(false);
  }

  const action = !isFirst ? "Réessayer" : confirming ? "Confirmer le versement de" : "Verser";
  return (
    <>
      <button
        type="button"
        disabled={sending || data.unstaffed.length > 0 || data.pending_tips > 0}
        onClick={pay}
        onBlur={() => setConfirming(false)}
      >
        {sending ? "Envoi…" : `${action} ${formatCents(cents)}${confirming ? " ?" : ""}`}
      </button>
      <p className="hint">
        {isFirst
          ? "Ensuite, les montants et le planning de ce mois ne changent plus."
          : "Sans risque : personne n'est payé deux fois."}
      </p>
    </>
  );
}
