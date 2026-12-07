import os
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from .models import User

PW = 'Zx-9271-qwerty-test'


def make_user(name='u', role=User.Role.CUSTOMER, **kw):
    return User.objects.create_user(
        name, f'{name}@x.com', PW, full_name=name.upper(), role=role, **kw)


class SmokeTests(TestCase):
    def test_register_forces_customer_role(self):
        self.client.post('/register/', {
            'full_name': 'A B', 'email': 'a@x.com', 'username': 'a',
            'password': PW, 'password_confirm': PW, 'role': 'STAFF'})
        u = User.objects.get(email='a@x.com')
        self.assertEqual((u.role, u.is_active), ('CUSTOMER', True))

    def test_customer_gets_403_on_staff_dashboard(self):
        self.client.force_login(make_user('b'))
        self.assertEqual(self.client.get('/staff/').status_code, 403)


class RegisterTests(TestCase):
    def post(self, **over):
        data = {'full_name': 'New User', 'email': 'new@x.com', 'username': 'new',
                'password': PW, 'password_confirm': PW}
        data.update(over)
        return self.client.post('/register/', data)

    def test_success_creates_user_and_logs_in(self):
        r = self.post()
        self.assertRedirects(r, '/', fetch_redirect_response=False)
        u = User.objects.get(email='new@x.com')
        self.assertEqual(self.client.session['_auth_user_id'], str(u.pk))

    def test_duplicate_email(self):
        make_user('dup')
        r = self.post(email='DUP@x.com')
        self.assertEqual(r.status_code, 200)
        self.assertIn('email', r.context['form'].errors)
        self.assertEqual(User.objects.count(), 1)

    def test_duplicate_username(self):
        make_user('dup')
        r = self.post(username='dup')
        self.assertIn('username', r.context['form'].errors)
        self.assertEqual(User.objects.count(), 1)

    def test_password_mismatch(self):
        r = self.post(password_confirm=PW + 'x')
        self.assertIn('password_confirm', r.context['form'].errors)
        self.assertFalse(User.objects.exists())

    def test_invalid_email(self):
        r = self.post(email='not-an-email')
        self.assertIn('email', r.context['form'].errors)
        self.assertFalse(User.objects.exists())

    def test_password_stored_hashed(self):
        self.post()
        u = User.objects.get(email='new@x.com')
        self.assertNotEqual(u.password, PW)
        self.assertTrue(u.password.startswith('pbkdf2_'))
        self.assertTrue(u.check_password(PW))

    def test_posted_role_staff_ignored(self):
        self.post(role='STAFF', is_staff='on', is_superuser='on')
        u = User.objects.get(email='new@x.com')
        self.assertEqual(u.role, 'CUSTOMER')
        self.assertFalse(u.is_staff or u.is_superuser)


class AuthTests(TestCase):
    def login(self, email, pw=PW):
        return self.client.post('/login/', {'username': email, 'password': pw})

    def test_login_success_by_email(self):
        u = make_user('c')
        r = self.login('C@x.com')
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.session['_auth_user_id'], str(u.pk))

    def test_login_by_username_rejected(self):
        make_user('c')
        r = self.login('c')
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_failure_wrong_password(self):
        make_user('c')
        r = self.login('c@x.com', 'wrong-pass-123')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context['form'].errors)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_inactive_user_cannot_login(self):
        make_user('c', is_active=False)
        r = self.login('c@x.com')
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_post_ends_session(self):
        self.client.force_login(make_user('c'))
        r = self.client.post('/logout/')
        self.assertEqual(r.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_get_not_allowed(self):
        self.client.force_login(make_user('c'))
        self.assertEqual(self.client.get('/logout/').status_code, 405)
        self.assertIn('_auth_user_id', self.client.session)

    def test_login_required_redirects(self):
        for url in ('/dashboard/', '/staff/', '/profile/', '/profile/edit/'):
            r = self.client.get(url)
            self.assertRedirects(r, f'/login/?next={url}', fetch_redirect_response=False)

    def test_role_redirect_after_login(self):
        make_user('c')
        make_user('s', role=User.Role.STAFF)
        for email, dest in (('c@x.com', '/dashboard/'), ('s@x.com', '/staff/')):
            self.client.logout()
            r = self.login(email)
            self.assertRedirects(r, '/', fetch_redirect_response=False)
            self.assertRedirects(self.client.get('/'), dest, fetch_redirect_response=False)

    def test_role_403_both_ways(self):
        self.client.force_login(make_user('c'))
        self.assertEqual(self.client.get('/dashboard/').status_code, 200)
        self.assertEqual(self.client.get('/staff/').status_code, 403)
        self.client.force_login(make_user('s', role=User.Role.STAFF))
        self.assertEqual(self.client.get('/staff/').status_code, 200)
        self.assertEqual(self.client.get('/dashboard/').status_code, 403)
