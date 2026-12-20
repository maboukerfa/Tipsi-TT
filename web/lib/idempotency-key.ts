/**
 * A random UUID (version 4), sent as the idempotency key. The server makes
 * the tip ID.
 *
 * Not crypto.randomUUID(): browsers hide it on plain http://, so it would be
 * missing on a phone testing the demo through http://<computer's address>.
 */
export function newKey(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));

  // The bits that mark a version 4 UUID. The other 122 stay random.
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;

  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
}

/** What keyFor needs from the tab's sessionStorage. */
type TabStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

// The tip being paid in this tab, e.g. {"key": "6f1c…", "cents": 500}.
const ATTEMPT_KEY = "tip-key";

type Attempt = { key: string; cents: number };

/**
 * The key to pay these cents with. Another amount is another tip.
 *
 * Kept in the tab, not in the page: a retry after a refresh is the same tip,
 * charged once. Not localStorage: days later, the same amount would land on
 * the old tip instead of paying.
 */
export function keyFor(cents: number, tab: TabStorage = sessionStorage): string {
  const saved = tab.getItem(ATTEMPT_KEY);
  const attempt: Attempt | null = saved ? JSON.parse(saved) : null;
  if (attempt?.cents === cents) {
    return attempt.key;
  }

  const key = newKey();
  tab.setItem(ATTEMPT_KEY, JSON.stringify({ key, cents }));
  return key;
}

/** Call once the server has the tip, so the next one gets a new key. */
export function forgetKey(tab: TabStorage = sessionStorage): void {
  tab.removeItem(ATTEMPT_KEY);
}
