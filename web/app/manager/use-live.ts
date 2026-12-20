import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { isLoggedOut } from "@/lib/api";

const REFRESH_MS = 3_000;

/**
 * Data from the API, refreshed by itself. `load` must stay the same function
 * between renders: a new one means another question.
 *
 * `change` runs an action, then shows its effect at once.
 */
export function useLive<Data>(load: () => Promise<Data>) {
  const router = useRouter();
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");

  // Answers can arrive out of order. Only the last question counts.
  const lastRequest = useRef(0);
  const ignorePending = useCallback(() => {
    lastRequest.current++;
  }, []);

  const fail = useCallback(
    (failure: unknown, message: string) => {
      if (isLoggedOut(failure)) {
        router.replace("/login");
        return;
      }

      setError(message);
    },
    [router],
  );

  const refresh = useCallback(async () => {
    const request = ++lastRequest.current;
    try {
      const latest = await load();
      if (request === lastRequest.current) {
        setData(latest);
        setError("");
      }
    } catch (failure) {
      if (request === lastRequest.current) {
        fail(failure, "Connexion perdue. Nouvelle tentative…");
      }
    }
  }, [load, fail]);

  useEffect(() => {
    const first = setTimeout(refresh);
    const timer = setInterval(refresh, REFRESH_MS);

    return () => {
      // Another question, or we left the page.
      ignorePending();
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [refresh, ignorePending]);

  const change = useCallback(
    async (action: () => Promise<void>) => {
      try {
        await action();
      } catch (failure) {
        fail(failure, "Action impossible. Réessayez.");
        return;
      }

      await refresh();
    },
    [fail, refresh],
  );

  return { data, error, change };
}
