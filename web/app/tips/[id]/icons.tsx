/** A quarter of a circle, turning. */
export function Spinner() {
  return (
    <svg viewBox="0 0 24 24" className="spinner" aria-hidden>
      <circle cx="12" cy="12" r="10" />
      <path d="M12 2a10 10 0 0 1 10 10" />
    </svg>
  );
}

const CIRCLE = "M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20";

/** The circle is drawn first, then the check. `pathLength` makes every line 1 long. */
export function AnimatedCheck() {
  return (
    <svg viewBox="0 0 24 24" className="drawn check" aria-hidden>
      <path d={CIRCLE} pathLength={1} />
      <path d="M7.5 12.5l3 3 6-6.5" pathLength={1} />
    </svg>
  );
}

/** The circle, then one line after the other. */
export function AnimatedCross() {
  return (
    <svg viewBox="0 0 24 24" className="drawn cross" aria-hidden>
      <path d={CIRCLE} pathLength={1} />
      <path d="M8.5 8.5l7 7" pathLength={1} />
      <path d="M15.5 8.5l-7 7" pathLength={1} />
    </svg>
  );
}
