import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { isLoggedOut, logout } from "@/lib/api";

import { ExitIcon, PersonIcon } from "./icons";
import { ErrorMessage } from "./messages";

export function Header({ title }: { title?: string }) {
  const router = useRouter();
  const [error, setError] = useState("");

  async function leave() {
    try {
      await logout();
    } catch (failure) {
      // Without an answer, the session may still be open: don't pretend.
      if (!isLoggedOut(failure)) {
        setError("Déconnexion impossible. Réessayez.");
        return;
      }
    }

    router.replace("/login");
  }

  return (
    <>
      <header className="bar">
        <h1>{title}</h1>
        <nav aria-label="Compte">
          <Link href="/" className="icon" aria-label="Page client" title="Page client">
            <PersonIcon />
          </Link>
          <button
            type="button"
            className="icon"
            aria-label="Se déconnecter"
            title="Se déconnecter"
            onClick={leave}
          >
            <ExitIcon />
          </button>
        </nav>
      </header>
      <ErrorMessage text={error} />
    </>
  );
}
