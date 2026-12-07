from django.contrib import admin

from .models import ServiceCounter


@admin.register(ServiceCounter)
class ServiceCounterAdmin(admin.ModelAdmin):
    list_display = ('counter_name', 'description', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('counter_name',)
