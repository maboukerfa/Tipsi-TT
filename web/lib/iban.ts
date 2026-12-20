// To warn about a typing error early. The API has the final say.

const SHAPE = /^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/;

/** "fr76 9999 9000..." -> true if the control digits match. */
export function isIban(text: string): boolean {
  const iban = text.replace(/\s/g, "").toUpperCase();
  if (!SHAPE.test(iban)) {
    return false;
  }

  // Country and control digits last, letters as numbers: A = 10, B = 11...
  const digits = (iban.slice(4) + iban.slice(0, 4)).replace(/[A-Z]/g, (letter) =>
    String(parseInt(letter, 36)),
  );
  return BigInt(digits) % BigInt(97) === BigInt(1);
}
