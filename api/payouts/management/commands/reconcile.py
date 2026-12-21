from django.core.management.base import BaseCommand, CommandError

from payouts.services import settle_missed_payouts
from tips.services import settle_missed_tips


class Command(BaseCommand):
    help = "Ask the provider for the results whose webhook never came."

    def handle(self, *args, **options):
        # Both run, whatever the other's errors: a bad answer about one tip
        # used to skip every payout, at every run.
        unanswered = settle_missed_tips() + settle_missed_payouts()

        # Still a failure for whoever watches the exit code.
        if unanswered:
            raise CommandError(f"No usable answer from the provider for {unanswered} results.")
