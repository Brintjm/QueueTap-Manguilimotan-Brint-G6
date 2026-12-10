from django.db import models


class ServiceCounter(models.Model):
    counter_name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['counter_name']

    def has_entries(self):
        # QueueEntry (related_name='entries') arrives in a later phase.
        return hasattr(self, 'entries') and self.entries.exists()

    def __str__(self):
        return self.counter_name
