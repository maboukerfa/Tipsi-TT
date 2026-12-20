"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { ApiError, HttpStatus, login } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSending(true);

    try {
      await login(username, password);
      router.replace("/manager");
    } catch (failure) {
      const wrong = failure instanceof ApiError && failure.status === HttpStatus.Unauthorized;
      setError(
        wrong
          ? "Identifiant ou mot de passe incorrect."
          : "Connexion impossible. Réessayez dans un instant.",
      );
      setSending(false);
    }
  }

  return (
    <main>
      <h1>Espace gérant</h1>

      <form onSubmit={submit}>
        <label className="field">
          Identifiant
          <input
            autoComplete="username"
            autoCapitalize="none"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
          />
        </label>
        <label className="field">
          Mot de passe
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </label>

        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}

        <button type="submit" disabled={sending}>
          {sending ? "Connexion…" : "Se connecter"}
        </button>
      </form>
    </main>
  );
}
