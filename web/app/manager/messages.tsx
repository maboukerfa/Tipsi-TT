export function ErrorMessage({ text }: { text: string }) {
  return (
    text && (
      <p role="alert" className="error">
        {text}
      </p>
    )
  );
}

/** Until the first answer. */
export function Loading({ error }: { error: string }) {
  return error ? <ErrorMessage text={error} /> : <p className="loading">Chargement…</p>;
}
