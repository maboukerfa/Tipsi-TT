from django.test import SimpleTestCase

from team.iban import parse_iban

GOOD = "FR7699999000010000000018933"


class IbanTest(SimpleTestCase):
    def test_removes_spaces(self):
        self.assertEqual(parse_iban("fr76 9999 9000 0100 0000 0018 933"), GOOD)

    def test_other_countries(self):
        """Examples of the IBAN standard, with letters and other lengths."""
        for iban in ["GB82WEST12345698765432", "BE68539007547034"]:
            with self.subTest(iban):
                self.assertEqual(parse_iban(iban), iban)

    def test_one_wrong_digit(self):
        for position in range(4, len(GOOD)):
            wrong = "1" if GOOD[position] != "1" else "2"
            with self.subTest(position), self.assertRaises(ValueError):
                parse_iban(GOOD[:position] + wrong + GOOD[position + 1 :])

    def test_two_digits_swapped(self):
        with self.assertRaises(ValueError):
            parse_iban(GOOD.replace("933", "393"))

    def test_not_an_iban(self):
        for text in ["", "FR76", "7699999000010000000018933", "FR76-9999-9000", GOOD + "0" * 10]:
            with self.subTest(text), self.assertRaises(ValueError):
                parse_iban(text)
