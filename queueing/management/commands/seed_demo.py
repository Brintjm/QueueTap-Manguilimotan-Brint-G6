import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from accounts.models import User
from queueing.models import QueueEntry, ServiceCounter
from .seed_counters import COUNTERS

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
        with transaction.atomic():
            for name in COUNTERS:
                ServiceCounter.objects.get_or_create(counter_name=name)
            for email, username, full_name, role in ACCOUNTS:
                if not User.objects.filter(email=email).exists():
                    User.objects.create_user(
                        username=username,
                        email=email,
                        password=password,
                        full_name=full_name,
                        role=role,
                    )
            customer = User.objects.get(email=ACCOUNTS[0][0])
            today = timezone.localdate()
            if not QueueEntry.objects.filter(
                user=customer, queue_date=today, status__in=QueueEntry.ACTIVE
            ).exists():
                counter = ServiceCounter.objects.filter(is_active=True).first()
                if counter:
                    last_number = QueueEntry.objects.filter(
                        counter=counter, queue_date=today
                    ).aggregate(max_number=Max('queue_number'))['max_number'] or 0
                    QueueEntry.objects.create(
                        user=customer,
                        counter=counter,
                        queue_date=today,
                        queue_number=last_number + 1,
                    )
        self.stdout.write(self.style.SUCCESS('Demo data ready.'))
