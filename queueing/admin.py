from django.contrib import admin

from .models import QueueEntry, ServiceCounter


@admin.register(ServiceCounter)
class ServiceCounterAdmin(admin.ModelAdmin):
    list_display = ('counter_name', 'description', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('counter_name',)


@admin.register(QueueEntry)
class QueueEntryAdmin(admin.ModelAdmin):
    list_display = ('counter', 'queue_date', 'queue_number', 'user', 'status')
    list_filter = ('status', 'counter', 'queue_date')
