import jwt
from django.conf import settings
from rest_framework.test import APITestCase

from .models import User

PASSWORD = 'Blue-river-2026'


class AccountTests(APITestCase):
    def register(self, **extra):
        data = {'username': 'abebe', 'email': 'abebe@example.com', 'password': PASSWORD}
        data.update(extra)
        return self.client.post('/api/users/register/', data, format='json')

    def login(self, username='abebe', password=PASSWORD):
        data = {'username': username, 'password': password}
        return self.client.post('/api/users/login/', data, format='json')

    def use_token(self):
        token = self.login().data['access']
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + token)

    def test_register_hashes_password(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertNotIn('password', response.data)
        user = User.objects.get(username='abebe')
        self.assertNotEqual(user.password, PASSWORD)
        self.assertEqual(user.role, 'attendee')

    def test_cannot_register_as_admin_or_gate_staff(self):
        for role in ['admin', 'gate_staff']:
            self.assertEqual(self.register(role=role).status_code, 400)

    def test_weak_password_and_same_email_rejected(self):
        self.assertEqual(self.register(password='123').status_code, 400)
        self.register()
        response = self.register(username='other', email='ABEBE@example.com')
        self.assertEqual(response.status_code, 400)

    def test_login_token_has_role(self):
        self.register(role='organizer')
        response = self.login()
        self.assertEqual(response.status_code, 200)
        claims = jwt.decode(response.data['access'], settings.SIMPLE_JWT['SIGNING_KEY'],
                            algorithms=['HS256'])
        self.assertEqual(claims['role'], 'organizer')
        self.assertIn('user_id', claims)

    def test_wrong_password(self):
        self.register()
        self.assertEqual(self.login(password='nope').status_code, 401)

    def test_me_needs_login(self):
        self.assertEqual(self.client.get('/api/users/me/').status_code, 401)
        self.register()
        self.use_token()
        self.assertEqual(self.client.get('/api/users/me/').data['username'], 'abebe')

    def test_only_admin_sees_all_users(self):
        self.register()
        self.use_token()
        self.assertEqual(self.client.get('/api/users/').status_code, 403)
        User.objects.filter(username='abebe').update(role='admin')
        self.assertEqual(self.client.get('/api/users/').status_code, 200)
