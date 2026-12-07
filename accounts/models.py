from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Email is the sign-in identifier (USERNAME_FIELD); username is kept as a unique display handle."""

    class Role(models.TextChoices):
        CUSTOMER = 'CUSTOMER', 'Customer'
        STAFF = 'STAFF', 'Staff'

    full_name = models.CharField(max_length=100)
    email = models.EmailField(max_length=150, unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    contact_number = models.CharField(max_length=30, blank=True)
    profile_photo = models.ImageField(upload_to='profile_photos/', blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'full_name']

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=['CUSTOMER', 'STAFF']), name='user_role_valid'
            )
        ]

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()  # emails stored lowercase => case-insensitive uniqueness
        super().save(*args, **kwargs)

    @property
    def is_staff_role(self):
        return self.role == self.Role.STAFF

    def __str__(self):
        return self.email
