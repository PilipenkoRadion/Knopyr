from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from analytics.models import ChannelMetric, GroupMetric
from functions_kronyr.forms import (
    ChannelAddForm,
    ChannelSearchForm,
    CodeForm,
    GroupAddForm,
    PasswordForm,
    PhoneForm,
)
from functions_kronyr.models import TelegramChannels, TelegramGroups

User = get_user_model()

MOCK_PATH = "functions_kronyr.views.TelegramAnalyticsClient"

CHANNEL_RESULT = {
    "channel_id": "@some_channel",
    "title": "Some Channel",
    "is_group": False,
    "subscribers": 1000,
    "description": "desc",
    "posts_analyzed": 30,
    "avg_views": 500,
    "avg_forwards": 10,
    "engagement_rate": 5.0,
    "media_ratio": 20.0,
}

GROUP_RESULT = {
    "channel_id": "@some_group",
    "title": "Some Group",
    "is_group": True,
    "subscribers": 200,
    "description": "group desc",
    "posts_analyzed": 15,
    "active_participants": 8,
    "messages_per_active_user": 1.9,
}


class ModelStrTests(TestCase):
    def test_channel_str(self):
        channel = TelegramChannels.objects.create(channel_id="@c1", channel_name="Channel 1")
        self.assertEqual(str(channel), "Channel 1")

    def test_group_str(self):
        group = TelegramGroups.objects.create(group_id="@g1", group_name="Group 1")
        self.assertEqual(str(group), "Group 1")


class FormsTests(TestCase):
    def test_channel_add_form_valid(self):
        form = ChannelAddForm(data={"channel_id": "@my_channel"})
        self.assertTrue(form.is_valid())

    def test_channel_add_form_requires_channel_id(self):
        form = ChannelAddForm(data={"channel_id": ""})
        self.assertFalse(form.is_valid())

    def test_group_add_form_valid(self):
        form = GroupAddForm(data={"group_id": "@my_group"})
        self.assertTrue(form.is_valid())

    def test_channel_search_form_valid(self):
        form = ChannelSearchForm(data={"search_query": "@anything"})
        self.assertTrue(form.is_valid())

    def test_phone_form_valid(self):
        form = PhoneForm(data={"phone": "+380501234567"})
        self.assertTrue(form.is_valid())

    def test_code_form_valid(self):
        form = CodeForm(data={"code": "12345"})
        self.assertTrue(form.is_valid())

    def test_password_form_allows_blank(self):
        form = PasswordForm(data={"password": ""})
        self.assertTrue(form.is_valid())


class AuthViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ivan", password="pass12345")

    def test_login_page_loads(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    @patch(MOCK_PATH)
    def test_login_redirects_to_telegram_auth_when_not_authorized(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = False
        response = self.client.post(
            reverse("login"), {"username": "ivan", "password": "pass12345"}
        )
        self.assertRedirects(response, reverse("telegram_auth_phone"))

    @patch(MOCK_PATH)
    def test_login_redirects_to_channels_when_telegram_authorized(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        response = self.client.post(
            reverse("login"), {"username": "ivan", "password": "pass12345"}
        )
        self.assertRedirects(response, reverse("telegram_channels_list"))

    def test_register_page_loads(self):
        response = self.client.get(reverse("register"))
        self.assertEqual(response.status_code, 200)

    @patch(MOCK_PATH)
    def test_register_creates_user_and_redirects_to_telegram_auth(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = False
        response = self.client.post(
            reverse("register"),
            {
                "username": "newuser",
                "password1": "SuperStrongPass123",
                "password2": "SuperStrongPass123",
            },
        )
        self.assertRedirects(response, reverse("telegram_auth_phone"))
        self.assertTrue(User.objects.filter(username="newuser").exists())

    def test_logout_redirects_to_login(self):
        self.client.login(username="ivan", password="pass12345")
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"))


class ChannelGroupListDetailTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ivan", password="pass12345")
        self.client.login(username="ivan", password="pass12345")
        self.channel = TelegramChannels.objects.create(channel_id="@c1", channel_name="C1")
        self.group = TelegramGroups.objects.create(group_id="@g1", group_name="G1")
        ChannelMetric.objects.create(channel=self.channel, subscribers=100, avg_views=50)
        GroupMetric.objects.create(group=self.group, members=40, active_participants=5)

    def test_channel_list_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("telegram_channels_list"))
        self.assertEqual(response.status_code, 302)

    def test_channel_list_ok(self):
        response = self.client.get(reverse("telegram_channels_list"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.channel, response.context["channels"])

    def test_group_list_ok(self):
        response = self.client.get(reverse("telegram_groups_list"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.group, response.context["groups"])

    def test_channel_detail_context_has_chart_data(self):
        response = self.client.get(reverse("telegram_channel_detail", args=[self.channel.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.context["latest"])
        self.assertIn("chart_subscribers", response.context)

    def test_group_detail_context_has_chart_data(self):
        response = self.client.get(reverse("telegram_group_detail", args=[self.group.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.context["latest"])
        self.assertIn("chart_members", response.context)


class ChannelCreateViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ivan", password="pass12345")
        self.client.login(username="ivan", password="pass12345")

    @patch(MOCK_PATH)
    def test_create_channel_success(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = CHANNEL_RESULT
        response = self.client.post(
            reverse("telegram_channel_add"), {"channel_id": "@some_channel"}
        )
        self.assertRedirects(response, reverse("telegram_channels_list"))
        channel = TelegramChannels.objects.get(channel_id="@some_channel")
        self.assertEqual(channel.channel_name, "Some Channel")
        self.assertEqual(channel.metrics.count(), 1)

    @patch(MOCK_PATH)
    def test_create_channel_redirects_when_telegram_not_authorized(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = False
        response = self.client.post(
            reverse("telegram_channel_add"), {"channel_id": "@some_channel"}
        )
        self.assertRedirects(response, reverse("telegram_auth_phone"))

    @patch(MOCK_PATH)
    def test_create_channel_not_found(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = None
        response = self.client.post(
            reverse("telegram_channel_add"), {"channel_id": "@missing"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(TelegramChannels.objects.filter(channel_id="@missing").exists())

    @patch(MOCK_PATH)
    def test_create_channel_rejects_group_result(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = GROUP_RESULT
        response = self.client.post(
            reverse("telegram_channel_add"), {"channel_id": "@some_group"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(TelegramChannels.objects.filter(channel_id="@some_group").exists())

    @patch(MOCK_PATH)
    def test_create_channel_api_error(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.side_effect = Exception("boom")
        response = self.client.post(
            reverse("telegram_channel_add"), {"channel_id": "@err"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(TelegramChannels.objects.filter(channel_id="@err").exists())


class GroupCreateViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ivan", password="pass12345")
        self.client.login(username="ivan", password="pass12345")

    @patch(MOCK_PATH)
    def test_create_group_success(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = GROUP_RESULT
        response = self.client.post(
            reverse("telegram_group_add"), {"group_id": "@some_group"}
        )
        self.assertRedirects(response, reverse("telegram_groups_list"))
        group = TelegramGroups.objects.get(group_id="@some_group")
        self.assertEqual(group.group_name, "Some Group")
        self.assertEqual(group.metrics.count(), 1)

    @patch(MOCK_PATH)
    def test_create_group_rejects_channel_result(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = CHANNEL_RESULT
        response = self.client.post(
            reverse("telegram_group_add"), {"group_id": "@some_channel"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(TelegramGroups.objects.filter(group_id="@some_channel").exists())

    @patch(MOCK_PATH)
    def test_create_group_not_found(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = None
        response = self.client.post(
            reverse("telegram_group_add"), {"group_id": "@missing"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(TelegramGroups.objects.filter(group_id="@missing").exists())


class RefreshViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ivan", password="pass12345")
        self.client.login(username="ivan", password="pass12345")
        self.channel = TelegramChannels.objects.create(channel_id="@c1", channel_name="Old Name")
        self.group = TelegramGroups.objects.create(group_id="@g1", group_name="Old Group")

    @patch(MOCK_PATH)
    def test_refresh_channel_success(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = CHANNEL_RESULT
        response = self.client.post(
            reverse("telegram_channel_refresh", args=[self.channel.pk])
        )
        self.assertRedirects(
            response, reverse("telegram_channel_detail", args=[self.channel.pk])
        )
        self.channel.refresh_from_db()
        self.assertEqual(self.channel.channel_name, "Some Channel")
        self.assertEqual(self.channel.metrics.count(), 1)

    @patch(MOCK_PATH)
    def test_refresh_channel_not_authorized(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = False
        response = self.client.post(
            reverse("telegram_channel_refresh", args=[self.channel.pk])
        )
        self.assertRedirects(
            response, reverse("telegram_channel_detail", args=[self.channel.pk])
        )
        self.assertEqual(self.channel.metrics.count(), 0)

    @patch(MOCK_PATH)
    def test_refresh_group_success(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = GROUP_RESULT
        response = self.client.post(
            reverse("telegram_group_refresh", args=[self.group.pk])
        )
        self.assertRedirects(
            response, reverse("telegram_group_detail", args=[self.group.pk])
        )
        self.group.refresh_from_db()
        self.assertEqual(self.group.group_name, "Some Group")
        self.assertEqual(self.group.metrics.count(), 1)

    @patch(MOCK_PATH)
    def test_refresh_channel_not_found_in_telegram(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = None
        response = self.client.post(
            reverse("telegram_channel_refresh", args=[self.channel.pk])
        )
        self.assertRedirects(
            response, reverse("telegram_channel_detail", args=[self.channel.pk])
        )
        self.assertEqual(self.channel.metrics.count(), 0)


class SearchViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ivan", password="pass12345")
        self.client.login(username="ivan", password="pass12345")

    @patch(MOCK_PATH)
    def test_search_success(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = CHANNEL_RESULT
        response = self.client.post(
            reverse("telegram_channel_search"), {"search_query": "@some_channel"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["result"], CHANNEL_RESULT)

    @patch(MOCK_PATH)
    def test_search_redirects_when_not_authorized(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = False
        response = self.client.post(
            reverse("telegram_channel_search"), {"search_query": "@x"}
        )
        self.assertRedirects(response, reverse("telegram_auth_phone"))

    @patch(MOCK_PATH)
    def test_search_handles_error(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.side_effect = Exception("api down")
        response = self.client.post(
            reverse("telegram_channel_search"), {"search_query": "@x"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["result"])


class TelegramAuthFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ivan", password="pass12345")
        self.client.login(username="ivan", password="pass12345")

    @patch(MOCK_PATH)
    def test_phone_step_success(self, mock_client_cls):
        mock_client_cls.return_value.send_code.return_value = "hash123"
        response = self.client.post(
            reverse("telegram_auth_phone"), {"phone": "+380501234567"}
        )
        self.assertRedirects(response, reverse("telegram_auth_code"))
        session = self.client.session
        self.assertEqual(session["tg_phone"], "+380501234567")
        self.assertEqual(session["tg_phone_code_hash"], "hash123")

    @patch(MOCK_PATH)
    def test_phone_step_error(self, mock_client_cls):
        mock_client_cls.return_value.send_code.side_effect = Exception("bad phone")
        response = self.client.post(
            reverse("telegram_auth_phone"), {"phone": "+380501234567"}
        )
        self.assertEqual(response.status_code, 200)

    @patch(MOCK_PATH)
    def test_code_step_success_no_2fa(self, mock_client_cls):
        session = self.client.session
        session["tg_phone"] = "+380501234567"
        session["tg_phone_code_hash"] = "hash123"
        session.save()
        mock_client_cls.return_value.confirm_code.return_value = {"status": "ok"}
        response = self.client.post(reverse("telegram_auth_code"), {"code": "12345"})
        self.assertRedirects(response, reverse("telegram_channels_list"))

    @patch(MOCK_PATH)
    def test_code_step_requires_password(self, mock_client_cls):
        session = self.client.session
        session["tg_phone"] = "+380501234567"
        session["tg_phone_code_hash"] = "hash123"
        session.save()
        mock_client_cls.return_value.confirm_code.return_value = {"status": "password_required"}
        response = self.client.post(reverse("telegram_auth_code"), {"code": "12345"})
        self.assertRedirects(response, reverse("telegram_auth_password"))

    def test_code_step_without_session_redirects_to_phone(self):
        response = self.client.post(reverse("telegram_auth_code"), {"code": "12345"})
        self.assertRedirects(response, reverse("telegram_auth_phone"))

    @patch(MOCK_PATH)
    def test_code_step_invalid_code(self, mock_client_cls):
        session = self.client.session
        session["tg_phone"] = "+380501234567"
        session["tg_phone_code_hash"] = "hash123"
        session.save()
        mock_client_cls.return_value.confirm_code.side_effect = Exception("invalid code")
        response = self.client.post(reverse("telegram_auth_code"), {"code": "00000"})
        self.assertEqual(response.status_code, 200)

    @patch(MOCK_PATH)
    def test_password_step_success(self, mock_client_cls):
        mock_client_cls.return_value.confirm_password.return_value = {"status": "ok"}
        response = self.client.post(
            reverse("telegram_auth_password"), {"password": "2fapass"}
        )
        self.assertRedirects(response, reverse("telegram_channels_list"))

    @patch(MOCK_PATH)
    def test_password_step_invalid(self, mock_client_cls):
        mock_client_cls.return_value.confirm_password.side_effect = Exception("wrong pass")
        response = self.client.post(
            reverse("telegram_auth_password"), {"password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)


class BaseAPITestCase(APITestCase):
    def _auth_as(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")

    def setUp(self):
        self.manager = User.objects.create_user(username="manager", password="pass12345")
        group = Group.objects.create(name="Analytics Managers")
        self.manager.groups.add(group)

        self.viewer = User.objects.create_user(username="viewer", password="pass12345")


class ChannelAPITests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.channel = TelegramChannels.objects.create(channel_id="@c1", channel_name="C1")
        ChannelMetric.objects.create(channel=self.channel, subscribers=10, avg_views=5)

    def test_list_requires_authentication(self):
        response = self.client.get(reverse("telegramchannels-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_viewer_can_list(self):
        self._auth_as(self.viewer)
        response = self.client.get(reverse("telegramchannels-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_viewer_can_retrieve_detail_with_metrics(self):
        self._auth_as(self.viewer)
        response = self.client.get(
            reverse("telegramchannels-detail", args=[self.channel.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["metrics"]), 1)

    def test_viewer_cannot_create(self):
        self._auth_as(self.viewer)
        with patch(MOCK_PATH) as mock_client_cls:
            mock_client_cls.return_value.is_authorized.return_value = True
            mock_client_cls.return_value.search_channel.return_value = CHANNEL_RESULT
            response = self.client.post(
                reverse("telegramchannels-list"), {"channel_id": "@new"}
            )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @patch(MOCK_PATH)
    def test_manager_can_create(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = CHANNEL_RESULT
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramchannels-list"), {"channel_id": "@new_channel"}
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(TelegramChannels.objects.filter(channel_id="@new_channel").exists())

    @patch(MOCK_PATH)
    def test_manager_create_when_telegram_not_authorized(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = False
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramchannels-list"), {"channel_id": "@new_channel"}
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    @patch(MOCK_PATH)
    def test_manager_create_not_found(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = None
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramchannels-list"), {"channel_id": "@missing"}
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    @patch(MOCK_PATH)
    def test_manager_create_rejects_group(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = GROUP_RESULT
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramchannels-list"), {"channel_id": "@some_group"}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch(MOCK_PATH)
    def test_manager_create_api_error(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.side_effect = Exception("boom")
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramchannels-list"), {"channel_id": "@err"}
        )
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

    @patch(MOCK_PATH)
    def test_manager_refresh_action(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = CHANNEL_RESULT
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramchannels-refresh", args=[self.channel.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.channel.refresh_from_db()
        self.assertEqual(self.channel.channel_name, "Some Channel")

    @patch(MOCK_PATH)
    def test_manager_refresh_action_not_authorized(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = False
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramchannels-refresh", args=[self.channel.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

    @patch(MOCK_PATH)
    def test_manager_can_delete(self, mock_client_cls):
        self._auth_as(self.manager)
        response = self.client.delete(
            reverse("telegramchannels-detail", args=[self.channel.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(TelegramChannels.objects.filter(pk=self.channel.pk).exists())


class GroupAPITests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.group = TelegramGroups.objects.create(group_id="@g1", group_name="G1")
        GroupMetric.objects.create(group=self.group, members=10, active_participants=3)

    def test_viewer_can_list(self):
        self._auth_as(self.viewer)
        response = self.client.get(reverse("telegramgroups-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    @patch(MOCK_PATH)
    def test_manager_can_create(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = GROUP_RESULT
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramgroups-list"), {"group_id": "@new_group"}
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    @patch(MOCK_PATH)
    def test_manager_create_rejects_channel(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = CHANNEL_RESULT
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramgroups-list"), {"group_id": "@some_channel"}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch(MOCK_PATH)
    def test_manager_create_not_found(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = None
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramgroups-list"), {"group_id": "@missing"}
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    @patch(MOCK_PATH)
    def test_manager_refresh_action(self, mock_client_cls):
        mock_client_cls.return_value.is_authorized.return_value = True
        mock_client_cls.return_value.search_channel.return_value = GROUP_RESULT
        self._auth_as(self.manager)
        response = self.client.post(
            reverse("telegramgroups-refresh", args=[self.group.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.group.refresh_from_db()
        self.assertEqual(self.group.group_name, "Some Group")

    def test_viewer_cannot_delete(self):
        self._auth_as(self.viewer)
        response = self.client.delete(
            reverse("telegramgroups-detail", args=[self.group.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)