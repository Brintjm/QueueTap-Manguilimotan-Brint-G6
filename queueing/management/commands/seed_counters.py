from django.core.management.base import BaseCommand

from queueing.models import ServiceCounter

COUNTERS = ['Registrar', 'Cashier', 'Library']


class Command(BaseCommand):
    help = 'Seed the standard service counters. Safe to re-run.'

    def handle(self, *args, **options):
        created_count = 0
        for name in COUNTERS:
            _, created = ServiceCounter.objects.get_or_create(counter_name=name)
            created_count += created

        self.stdout.write(self.style.SUCCESS(
            f'Service counters ready. Created {created_count}; '
            f'{len(COUNTERS) - created_count} already existed.'
        ))
