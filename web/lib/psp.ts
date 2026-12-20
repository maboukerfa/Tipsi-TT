// The only place that talks to the payment provider. The card goes there,
// never to our API: what comes back is a token, which alone cannot charge.

export enum TestCard {
  Accepted = "card_ok",
  Refused = "card_refused",
}

/** Serves only /tokens. The provider's merchant API is never published. */
const PSP_PUBLIC_PORT = 8011;

/**
 * Where the browser sends the card. Next.js writes NEXT_PUBLIC_PSP_URL into
 * the bundle at build time, e.g. https://psp.example.com behind a proxy that
 * only forwards 443. Unset: the page's own host on 8011, as with Compose.
 */
function pspUrl(): string {
  const configured = process.env.NEXT_PUBLIC_PSP_URL;
  if (configured) {
    return configured;
  }

  return `${location.protocol}//${location.hostname}:${PSP_PUBLIC_PORT}`;
}

export class PspError extends Error {
  constructor(readonly status: number) {
    super(`Payment provider answered ${status}`);
  }
}

/** The card, swapped for a token our API can pay with. */
export async function tokenizeCard(card: TestCard): Promise<string> {
  const response = await fetch(`${pspUrl()}/tokens`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ card }),
  });

  if (!response.ok) {
    throw new PspError(response.status);
  }

  const { token } = await response.json();
  return token;
}
