from django.core.management.base import BaseCommand, CommandError

from payouts.services import settle_missed_payouts
from tips.provider import ProviderError
from tips.services import settle_missed_tips


class Command(BaseCommand):
    help = "Ask the provider for the results whose webhook never came."

    def handle(self, *args, **options):
        try:
            settle_missed_tips()
            settle_missed_payouts()
        except ProviderError as error:
            raise CommandError(f"Payment provider unavailable: {error}") from error
