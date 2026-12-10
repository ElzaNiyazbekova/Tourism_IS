from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import MfaChallenge


class Command(BaseCommand):
    help = "Delete expired and consumed MFA challenges"

    def handle(self, *args, **options):
        cutoff = timezone.now()
        deleted, _ = MfaChallenge.objects.filter(expires_at__lt=cutoff).delete()
        consumed_deleted, _ = MfaChallenge.objects.filter(consumed_at__isnull=False).delete()
        deleted += consumed_deleted
        self.stdout.write(self.style.SUCCESS(f"Deleted {deleted} MFA challenges"))
