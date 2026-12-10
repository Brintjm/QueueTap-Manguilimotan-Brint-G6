import os

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from queueing.models import ServiceCounter

COUNTERS = ['Registrar', 'Cashier', 'Library']
ACCOUNTS = [
    ('customer@queuetap.test', 'democustomer', 'Demo Customer', User.Role.CUSTOMER),
    ('staff@queuetap.test', 'demostaff', 'Demo Staff', User.Role.STAFF),
]


class Command(BaseCommand):
    help = 'Seed demo counters and accounts. Password from DEMO_PASSWORD env var. Safe to re-run.'

    def handle(self, *args, **o):
        password = os.environ.get('DEMO_PASSWORD')
        if not password:
            raise CommandError('Set the DEMO_PASSWORD environment variable.')
        for name in COUNTERS:
            ServiceCounter.objects.get_or_create(counter_name=name)
        for email, username, full_name, role in ACCOUNTS:
            if not User.objects.filter(email=email).exists():
                User.objects.create_user(
                    username=username, email=email, password=password, full_name=full_name, role=role)
        self.stdout.write(self.style.SUCCESS('Demo data ready.'))
