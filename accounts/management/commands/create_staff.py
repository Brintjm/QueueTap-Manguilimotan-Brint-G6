import os
from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = 'Create a STAFF account. Password from STAFF_PASSWORD env var, else prompted (never echoed).'

    def add_arguments(self, parser):
        parser.add_argument('--email')
        parser.add_argument('--username')
        parser.add_argument('--full-name')

    def handle(self, *args, **o):
        email = (o['email'] or input('Email: ')).strip().lower()
        username = o['username'] or input('Username: ')
        full_name = o['full_name'] or input('Full name: ')
        password = os.environ.get('STAFF_PASSWORD') or getpass('Password: ')
        if not os.environ.get('STAFF_PASSWORD') and password != getpass('Password (again): '):
            raise CommandError('Passwords do not match.')
        if User.objects.filter(email=email).exists() or User.objects.filter(username=username).exists():
            raise CommandError('Email or username already in use.')
        try:
            validate_password(password)
        except ValidationError as e:
            raise CommandError(' '.join(e.messages))
        User.objects.create_user(
            username=username, email=email, password=password,
            full_name=full_name, role=User.Role.STAFF,
        )
        self.stdout.write(self.style.SUCCESS(f'Staff account created: {email}'))
