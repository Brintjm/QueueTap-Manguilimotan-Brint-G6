from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class QueueTapUserAdmin(UserAdmin):
    list_display = ('email', 'username', 'full_name', 'role', 'is_active')
    list_filter = ('role', 'is_active')
    search_fields = ('email', 'username', 'full_name')
    ordering = ('email',)
    fieldsets = UserAdmin.fieldsets + (
        ('QueueTap', {'fields': ('full_name', 'role', 'contact_number', 'profile_photo')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (None, {'fields': ('email', 'full_name', 'role')}),
    )
