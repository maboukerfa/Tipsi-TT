"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { createTip } from "@/lib/api";
import { forgetKey, keyFor } from "@/lib/idempotency-key";
import { formatCents, MAX_CENTS, MIN_CENTS, parseEuros } from "@/lib/money";
import { TestCard, tokenizeCard } from "@/lib/psp";

const PRESETS = [200, 500, 1000, 2000];
const FREE = "free";

const BAD_AMOUNT = `Entrez un montant entre ${formatCents(MIN_CENTS)} et ${formatCents(MAX_CENTS)}.`;
const NOT_SENT = "Le paiement n'a pas pu être lancé. Réessayez dans un instant.";

export default function TipFormPage() {
  const router = useRouter();
  const [choice, setChoice] = useState<number | typeof FREE>(PRESETS[1]);
  const [typed, setTyped] = useState("");
  const [card, setCard] = useState(TestCard.Accepted);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  const cents = choice === FREE ? parseEuros(typed) : choice;
  const valid = cents !== null && cents >= MIN_CENTS && cents <= MAX_CENTS;

  async function pay(event: FormEvent) {
    event.preventDefault();
    if (!valid) {
      setError(BAD_AMOUNT);
      return;
    }

    setError("");
    setSending(true);
    try {
      // The card goes to the provider; our API only ever sees the token.
      const token = await tokenizeCard(card);
      const tip = await createTip(keyFor(cents), cents, token);
      forgetKey();

      // The server makes the ID, so it shows in the address only after the 202.
      router.push(`/tips/${tip.id}`);
    } catch {
      setError(NOT_SENT);
      setSending(false);
    }
  }

  return (
    <main>
      <h1>Un pourboire pour l&apos;équipe</h1>
      <p className="hint">Il est partagé à parts égales entre les personnes présentes.</p>

      <form onSubmit={pay} noValidate>
        <fieldset>
          <legend>Montant</legend>
          <div className="choices">
            {PRESETS.map((preset) => (
              <label key={preset} className="choice">
                <input
                  type="radio"
                  name="amount"
                  checked={choice === preset}
                  onChange={() => setChoice(preset)}
                />
                {formatCents(preset)}
              </label>
            ))}
            <label className="choice wide">
              <input
                type="radio"
                name="amount"
                checked={choice === FREE}
                onChange={() => setChoice(FREE)}
              />
              Autre montant
            </label>
          </div>

          {choice === FREE && (
            <label className="field">
              Montant en euros
              <input
                inputMode="decimal"
                autoComplete="off"
                placeholder="12,50"
                value={typed}
                onChange={(event) => setTyped(event.target.value)}
                autoFocus
              />
            </label>
          )}
        </fieldset>

        <fieldset>
          <legend>Carte de test</legend>
          <div className="choices">
            <label className="choice">
              <input
                type="radio"
                name="card"
                checked={card === TestCard.Accepted}
                onChange={() => setCard(TestCard.Accepted)}
              />
              Acceptée
            </label>
            <label className="choice">
              <input
                type="radio"
                name="card"
                checked={card === TestCard.Refused}
                onChange={() => setCard(TestCard.Refused)}
              />
              Refusée
            </label>
          </div>
          <p className="hint">Démonstration : aucun vrai paiement.</p>
        </fieldset>

        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}

        <button type="submit" disabled={sending}>
          {sending ? "Envoi…" : valid ? `Payer ${formatCents(cents)}` : "Payer"}
        </button>
      </form>
    </main>
  );
}
