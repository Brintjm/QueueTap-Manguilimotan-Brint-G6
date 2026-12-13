from django.conf import settings
from django.db import models
from django.db.models import Q


class ServiceCounter(models.Model):
    counter_name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['counter_name']
        constraints = [
            models.CheckConstraint(
                condition=~Q(counter_name=''), name='service_counter_name_not_blank'
            )
        ]

    def has_entries(self):
        return self.entries.exists()

    def __str__(self):
        return self.counter_name


class QueueEntry(models.Model):
    class Status(models.TextChoices):
        WAITING = 'WAITING'
        CALLED = 'CALLED'
        SERVING = 'SERVING'
        COMPLETED = 'COMPLETED'
        MISSED = 'MISSED'
        CANCELLED = 'CANCELLED'

    ACTIVE = (Status.WAITING, Status.CALLED, Status.SERVING)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='queue_entries',
        limit_choices_to={'role': 'CUSTOMER'})
    counter = models.ForeignKey(ServiceCounter, on_delete=models.PROTECT, related_name='entries')
    called_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name='called_entries', limit_choices_to={'role': 'STAFF'})
    queue_date = models.DateField()
    queue_number = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.WAITING)
    created_at = models.DateTimeField(auto_now_add=True)
    called_at = models.DateTimeField(null=True, blank=True)
    serving_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['queue_date', 'counter', 'queue_number']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'counter', 'queue_date'], name='uniq_active_entry_per_user',
                condition=Q(status__in=['WAITING', 'CALLED', 'SERVING'])),  # BR-04
            models.UniqueConstraint(
                fields=['counter', 'queue_date'], name='uniq_serving_per_counter',
                condition=Q(status='SERVING')),  # BR-09
            models.UniqueConstraint(
                fields=['counter', 'queue_date'], name='uniq_called_per_counter',
                condition=Q(status='CALLED')),  # BR-18
            models.UniqueConstraint(
                fields=['counter', 'queue_date', 'queue_number'], name='uniq_number_per_counter_date'),  # BR-06
            models.CheckConstraint(condition=Q(queue_number__gt=0), name='queue_number_positive'),
            models.CheckConstraint(
                condition=Q(status__in=['WAITING', 'CALLED', 'SERVING', 'COMPLETED', 'MISSED', 'CANCELLED']),
                name='queue_entry_status_valid'),
        ]

    @property
    def is_active(self):
        return self.status in self.ACTIVE

    def position(self):
        """BR-14: 1 + earlier WAITING entries (same counter/date); None unless WAITING."""
        if self.status != self.Status.WAITING:
            return None
        return 1 + QueueEntry.objects.filter(
            counter=self.counter_id, queue_date=self.queue_date,
            status=self.Status.WAITING, queue_number__lt=self.queue_number).count()

    def __str__(self):
        return f'{self.counter} #{self.queue_number} ({self.queue_date}) {self.status}'
