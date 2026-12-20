import os

from django.core.management.base import BaseCommand
from django.db import transaction

from team.demo import create_manager, load_sample


class Command(BaseCommand):
    help = "Create the manager account and the sample data, if missing."

    @transaction.atomic
    def handle(self, *args, **options):
        create_manager(os.environ.get("MANAGER_PASSWORD", "pourboire"))
        load_sample()
