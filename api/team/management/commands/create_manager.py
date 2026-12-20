from django.conf import settings
from django.core.management.base import BaseCommand

from team.demo import create_manager


class Command(BaseCommand):
    help = "Create the manager account with MANAGER_PASSWORD, if missing."

    def handle(self, *args, **options):
        create_manager(settings.MANAGER_PASSWORD)
