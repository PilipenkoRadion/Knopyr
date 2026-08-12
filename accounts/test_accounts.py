from unittest.mock import MagicMock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.test import TestCase

from accounts.permissions import IsAnalyticsManager

User = get_user_model()


class UserModelTests(TestCase):
    def test_create_user_default_role_is_viewer(self):
        user = User.objects.create_user(username="ivan", password="pass12345")
        self.assertEqual(user.role, User.Role.VIEWER)
        self.assertTrue(user.check_password("pass12345"))
        self.assertIsNotNone(user.created_at)

    def test_create_user_with_explicit_role(self):
        user = User.objects.create_user(
            username="analyst1", password="pass12345", role=User.Role.ANALYST
        )
        self.assertEqual(user.role, "analyst")

    def test_role_choices_contain_expected_values(self):
        values = {choice.value for choice in User.Role}
        self.assertEqual(values, {"admin", "analyst", "viewer"})

    def test_str_returns_username(self):
        user = User.objects.create_user(username="petro", password="pass12345")
        self.assertEqual(str(user), "petro")

    def test_create_superuser(self):
        admin = User.objects.create_superuser(username="root", password="pass12345")
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_staff)


class IsAnalyticsManagerPermissionTests(TestCase):
    def setUp(self):
        self.permission = IsAnalyticsManager()
        self.view = MagicMock()

    def _request(self, user, method="GET"):
        request = MagicMock()
        request.user = user
        request.method = method
        return request

    def test_anonymous_user_denied(self):
        request = self._request(AnonymousUser(), method="GET")
        self.assertFalse(self.permission.has_permission(request, self.view))

    def test_no_user_on_request_denied(self):
        request = self._request(None, method="GET")
        self.assertFalse(self.permission.has_permission(request, self.view))

    def test_authenticated_user_can_read_safe_methods(self):
        user = User.objects.create_user(username="viewer1", password="pass12345")
        for method in ["GET", "HEAD", "OPTIONS"]:
            request = self._request(user, method=method)
            self.assertTrue(self.permission.has_permission(request, self.view))

    def test_regular_user_cannot_write(self):
        user = User.objects.create_user(username="viewer2", password="pass12345")
        request = self._request(user, method="POST")
        self.assertFalse(self.permission.has_permission(request, self.view))

    def test_superuser_can_write(self):
        admin = User.objects.create_superuser(username="root2", password="pass12345")
        request = self._request(admin, method="POST")
        self.assertTrue(self.permission.has_permission(request, self.view))

    def test_user_in_analytics_managers_group_can_write(self):
        user = User.objects.create_user(username="manager1", password="pass12345")
        group = Group.objects.create(name="Analytics Managers")
        user.groups.add(group)
        request = self._request(user, method="DELETE")
        self.assertTrue(self.permission.has_permission(request, self.view))

    def test_user_in_other_group_cannot_write(self):
        user = User.objects.create_user(username="manager2", password="pass12345")
        group = Group.objects.create(name="Some Other Group")
        user.groups.add(group)
        request = self._request(user, method="POST")
        self.assertFalse(self.permission.has_permission(request, self.view))