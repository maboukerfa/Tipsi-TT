"""Bank account numbers."""

import re

SHAPE = re.compile(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}")

# What the screens show of an IBAN: enough to recognise it.
VISIBLE_DIGITS = 4


def parse_iban(text):
    """ "fr76 9999 9000..." -> "FR7699999000...". Raises ValueError on a typing error.

    The two digits after the country check all the others. Country and digits
    move to the end, letters become numbers (A = 10, B = 11...), and the result
    must give 1 modulo 97.
    """
    iban = "".join(text.split()).upper()
    if not SHAPE.fullmatch(iban):
        raise ValueError("not an IBAN")

    number = int("".join(str(int(char, 36)) for char in iban[4:] + iban[:4]))
    if number % 97 != 1:
        raise ValueError("wrong control digits")

    return iban
