import os
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from queueing.models import QueueEntry, ServiceCounter
from queueing.services import join

PW = 'Zx-9271-qwerty-test'


def make_user(name, role):
    return User.objects.create_user(
        username=name, email=f'{name}@x.test', password=PW, full_name=name, role=role)


class StaffTestCase(TestCase):
    def setUp(self):
        self.staff = make_user('s', User.Role.STAFF)
        self.client.force_login(self.staff)


class AccessTests(TestCase):
    def test_anonymous_redirected_and_customer_403(self):
        c = ServiceCounter.objects.create(counter_name='A')
        urls = [reverse('counter_list'), reverse('counter_create'),
                reverse('counter_edit', args=[c.pk])]
        posts = [reverse('counter_toggle', args=[c.pk]), reverse('counter_delete', args=[c.pk])]
        for u in urls + posts:
            r = self.client.get(u)
            self.assertEqual(r.status_code, 302)
            self.assertIn(reverse('login'), r['Location'])
        self.client.force_login(make_user('c', User.Role.CUSTOMER))
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 403)
        for u in posts:
            self.assertEqual(self.client.post(u).status_code, 403)
        self.assertTrue(ServiceCounter.objects.filter(pk=c.pk, is_active=True).exists())


class CrudTests(StaffTestCase):
    def test_list_and_nav_link(self):
        ServiceCounter.objects.create(counter_name='Cashier')
        r = self.client.get(reverse('counter_list'))
        self.assertContains(r, 'Cashier')
        self.assertContains(r, reverse('counter_list'))

    def test_create(self):
        r = self.client.post(reverse('counter_create'), {'counter_name': ' Desk ', 'description': 'd', 'is_active': 'on'})
        self.assertRedirects(r, reverse('counter_list'))
        c = ServiceCounter.objects.get()
        self.assertEqual((c.counter_name, c.description, c.is_active), ('Desk', 'd', True))

    def test_duplicate_name_rejected(self):
        ServiceCounter.objects.create(counter_name='Desk')
        r = self.client.post(reverse('counter_create'), {'counter_name': 'Desk'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'already exists')
        self.assertContains(r, 'Please correct the errors below.')
        self.assertEqual(ServiceCounter.objects.count(), 1)

    def test_blank_counter_name_rejected_by_database(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ServiceCounter.objects.create(counter_name='')

    def test_edit(self):
        c = ServiceCounter.objects.create(counter_name='Desk')
        r = self.client.post(reverse('counter_edit', args=[c.pk]), {'counter_name': 'Desk 2', 'is_active': 'on'})
        self.assertRedirects(r, reverse('counter_list'))
        c.refresh_from_db()
        self.assertEqual(c.counter_name, 'Desk 2')

    def test_toggle_inactive_and_back(self):
        c = ServiceCounter.objects.create(counter_name='Desk')
        url = reverse('counter_toggle', args=[c.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url, {'is_active': 'false'})
        c.refresh_from_db()
        self.assertFalse(c.is_active)
        self.client.post(url, {'is_active': 'false'})
        c.refresh_from_db()
        self.assertFalse(c.is_active)
        self.client.post(url, {'is_active': 'true'})
        c.refresh_from_db()
        self.assertTrue(c.is_active)

    def test_toggle_rejects_invalid_state(self):
        c = ServiceCounter.objects.create(counter_name='Desk')
        self.client.post(reverse('counter_toggle', args=[c.pk]), {'is_active': 'invalid'})
        c.refresh_from_db()
        self.assertTrue(c.is_active)

    def test_delete(self):
        c = ServiceCounter.objects.create(counter_name='Desk')
        url = reverse('counter_delete', args=[c.pk])
        self.assertContains(self.client.get(reverse('counter_list')), 'Delete this counter?')
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertFalse(ServiceCounter.objects.exists())

    def test_delete_blocked_when_entries_exist(self):
        c = ServiceCounter.objects.create(counter_name='Desk')
        join(make_user('cust', User.Role.CUSTOMER), c)
        r = self.client.post(reverse('counter_delete', args=[c.pk]), follow=True)
        self.assertContains(r, 'Deactivate it instead')
        self.assertTrue(ServiceCounter.objects.filter(pk=c.pk).exists())


class SeedDemoTests(TestCase):
    def run_cmd(self, pw='demo-pass-123'):
        env = {'DEMO_PASSWORD': pw} if pw else {}
        with mock.patch.dict(os.environ, env):
            if not pw:
                os.environ.pop('DEMO_PASSWORD', None)
            out = StringIO()
            call_command('seed_demo', stdout=out)
        return out.getvalue()

    def test_missing_password_errors(self):
        with self.assertRaises(CommandError):
            self.run_cmd(pw=None)
        self.assertFalse(User.objects.exists())

    def test_creates_counters_and_accounts_without_printing_password(self):
        out = self.run_cmd()
        self.assertNotIn('demo-pass-123', out)
        self.assertEqual(set(ServiceCounter.objects.values_list('counter_name', flat=True)),
                         {'Registrar', 'Cashier', 'Library'})
        self.assertEqual(User.objects.get(email='customer@queuetap.test').role, User.Role.CUSTOMER)
        staff = User.objects.get(email='staff@queuetap.test')
        self.assertEqual(staff.role, User.Role.STAFF)
        self.assertTrue(staff.check_password('demo-pass-123'))
        self.assertTrue(QueueEntry.objects.filter(
            user__email='customer@queuetap.test',
            status=QueueEntry.Status.WAITING,
        ).exists())

    def test_idempotent(self):
        self.run_cmd()
        self.run_cmd()
        self.assertEqual(ServiceCounter.objects.count(), 3)
        self.assertEqual(User.objects.count(), 2)
        self.assertEqual(QueueEntry.objects.count(), 1)


class SeedCountersTests(TestCase):
    def test_creates_only_counters_and_is_idempotent(self):
        existing = ServiceCounter.objects.create(
            counter_name='Registrar', description='Existing description', is_active=False)

        call_command('seed_counters', stdout=StringIO())
        call_command('seed_counters', stdout=StringIO())

        self.assertEqual(
            set(ServiceCounter.objects.values_list('counter_name', flat=True)),
            {'Registrar', 'Cashier', 'Library'},
        )
        self.assertEqual(User.objects.count(), 0)
        existing.refresh_from_db()
        self.assertEqual(existing.description, 'Existing description')
        self.assertFalse(existing.is_active)
