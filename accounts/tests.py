from django.test import TestCase

from .models import User


class SmokeTests(TestCase):
    def test_register_forces_customer_role(self):
        pw = 'Zx-9271-qwerty-test'
        self.client.post('/register/', {
            'full_name': 'A B', 'email': 'a@x.com', 'username': 'a',
            'password': pw, 'password_confirm': pw, 'role': 'STAFF'})
        u = User.objects.get(email='a@x.com')
        self.assertEqual((u.role, u.is_active), ('CUSTOMER', True))

    def test_customer_gets_403_on_staff_dashboard(self):
        u = User.objects.create_user('b', 'b@x.com', 'pw-Zx-9271-b', full_name='B')
        self.client.force_login(u)
        self.assertEqual(self.client.get('/staff/').status_code, 403)
