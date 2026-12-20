from cryptography.fernet import InvalidToken
from django.db import connection
from django.test import TestCase, override_settings

from team.models import Member

IBAN = "FR7699999000010000000018933"


class EncryptedFieldTest(TestCase):
    def stored(self, member):
        """What a database dump shows."""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT iban FROM {Member._meta.db_table} WHERE id = %s", [member.id])
            return cursor.fetchone()[0]

    def test_database_never_sees_it(self):
        member = Member.objects.create(first_name="Ana", iban=IBAN)

        self.assertNotIn(IBAN, self.stored(member))
        self.assertEqual(Member.objects.get(id=member.id).iban, IBAN)

    def test_update_encrypts_too(self):
        # Editing a member and starting a payout both use update().
        member = Member.objects.create(first_name="Ana")

        Member.objects.filter(id=member.id).update(iban=IBAN)

        self.assertNotIn(IBAN, self.stored(member))
        self.assertEqual(Member.objects.get(id=member.id).iban, IBAN)

    def test_empty_stays_empty(self):
        # So "no IBAN" is still a plain query.
        member = Member.objects.create(first_name="Ana")

        self.assertEqual(self.stored(member), "")
        self.assertFalse(Member.objects.exclude(iban="").exists())

    def test_other_key_cannot_read(self):
        member = Member.objects.create(first_name="Ana", iban=IBAN)

        with override_settings(ENCRYPTION_KEY="another-key"), self.assertRaises(InvalidToken):
            Member.objects.get(id=member.id)
