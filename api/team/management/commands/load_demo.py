from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from team.demo import load_sample


class Command(BaseCommand):
    help = "With DEMO=1, add the sample data, if missing."

    @transaction.atomic
    def handle(self, *args, **options):
        # A real restaurant's first start must not fill it with fake people and tips.
        if not settings.DEMO:
            self.stdout.write("DEMO is not 1: no sample data.")
            return

        load_sample()
