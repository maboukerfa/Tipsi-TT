"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, getTip, HttpStatus, type Tip, TipStatus } from "@/lib/api";
import { formatCents } from "@/lib/money";

import { AnimatedCheck, AnimatedCross, Spinner } from "./icons";

const POLL_MS = 1_000;

// The provider normally answers within 5 seconds.
const SLOW_AFTER_MS = 30_000;
const SLOW_POLL_MS = 5_000;

export default function TipStatusPage() {
  const { id } = useParams<{ id: string }>();
  const [tip, setTip] = useState<Tip | null>(null);
  const [missing, setMissing] = useState(false);
  const [slow, setSlow] = useState(false);

  // Ask until the tip is settled.
  useEffect(() => {
    const startedAt = Date.now();
    let timer: ReturnType<typeof setTimeout>;
    let left = false;

    async function poll() {
      try {
        const latest = await getTip(id);
        if (left) {
          return;
        }

        setTip(latest);
        if (latest.status !== TipStatus.Pending) {
          return;
        }
      } catch (error) {
        if (left) {
          return;
        }

        if (error instanceof ApiError && error.status === HttpStatus.NotFound) {
          setMissing(true);
          return;
        }
        // Anything else is a network or server problem: keep asking.
      }

      const isSlow = Date.now() - startedAt > SLOW_AFTER_MS;
      setSlow(isSlow);
      timer = setTimeout(poll, isSlow ? SLOW_POLL_MS : POLL_MS);
    }

    poll();
    return () => {
      left = true;
      clearTimeout(timer);
    };
  }, [id]);

  return (
    <main className="status" aria-live="polite">
      {missing ? <Missing /> : <Status tip={tip} slow={slow} />}
    </main>
  );
}

function Missing() {
  return (
    <>
      <h1>Pourboire introuvable</h1>
      <p>Vérifiez l&apos;adresse de la page.</p>
      <Link href="/">Laisser un pourboire</Link>
    </>
  );
}

function Status({ tip, slow }: { tip: Tip | null; slow: boolean }) {
  if (tip?.status === TipStatus.Confirmed) {
    return (
      <>
        <AnimatedCheck />
        <h1>Merci !</h1>
        <p>
          Votre pourboire de <strong>{formatCents(tip.amount_cents)}</strong> est bien reçu.
        </p>
      </>
    );
  }

  if (tip?.status === TipStatus.Refused) {
    return (
      <>
        <AnimatedCross />
        <h1>Paiement refusé</h1>
        <p>Rien n&apos;a été débité.</p>
        <Link href="/">Réessayer</Link>
      </>
    );
  }

  // Charged, but not the amount asked: the restaurant must check.
  if (tip?.status === TipStatus.Held) {
    return (
      <>
        <h1>Paiement à vérifier</h1>
        <p>Le montant débité diffère de celui demandé. Le restaurant va vérifier.</p>
      </>
    );
  }

  return (
    <>
      <Spinner />
      <h1>Paiement en cours…</h1>
      {tip && <p>{formatCents(tip.amount_cents)}</p>}
      {slow && (
        <p>
          C&apos;est plus long que d&apos;habitude. Vous pouvez fermer cette page et y revenir plus
          tard.
        </p>
      )}
    </>
  );
}
