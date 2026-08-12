from unittest.mock import patch

from django.test import TestCase

from analytics.models import ChannelMetric, GroupMetric
from functions_kronyr.models import TelegramChannels, TelegramGroups
from functions_kronyr.tasks import refresh_channel_or_group_stats, refresh_all_stats


class RefreshChannelOrGroupStatsTests(TestCase):
    def setUp(self):
        self.channel = TelegramChannels.objects.create(
            channel_id="123", channel_name="Test Channel"
        )
        self.group = TelegramGroups.objects.create(
            group_id="456", group_name="Test Group"
        )

    @patch("functions_kronyr.tasks.TelegramAnalyticsClient")
    def test_creates_channel_metric_on_success(self, mock_client_cls):
        mock_client_cls.return_value.search_channel.return_value = {
            "is_group": False,
            "subscribers": 100,
            "avg_views": 50,
            "avg_forwards": 5,
            "engagement_rate": 12.5,
            "media_ratio": 30.0,
            "posts_analyzed": 20,
        }

        refresh_channel_or_group_stats("channel", self.channel.pk)

        self.assertEqual(ChannelMetric.objects.count(), 1)
        metric = ChannelMetric.objects.first()
        self.assertEqual(metric.subscribers, 100)

    @patch("functions_kronyr.tasks.TelegramAnalyticsClient")
    def test_creates_group_metric_on_success(self, mock_client_cls):
        mock_client_cls.return_value.search_channel.return_value = {
            "is_group": True,
            "subscribers": 200,
            "active_participants": 40,
            "messages_per_active_user": 3.5,
            "posts_analyzed": 15,
        }

        refresh_channel_or_group_stats("group", self.group.pk)

        self.assertEqual(GroupMetric.objects.count(), 1)
        metric = GroupMetric.objects.first()
        self.assertEqual(metric.messages_analyzed, 15)

    @patch("functions_kronyr.tasks.TelegramAnalyticsClient")
    def test_no_metric_created_when_entity_not_found(self, mock_client_cls):
        mock_client_cls.return_value.search_channel.return_value = None

        refresh_channel_or_group_stats("channel", self.channel.pk)

        self.assertEqual(ChannelMetric.objects.count(), 0)

    def test_unknown_model_name_does_nothing(self):
        refresh_channel_or_group_stats("something_else", 1)
        self.assertEqual(ChannelMetric.objects.count(), 0)
        self.assertEqual(GroupMetric.objects.count(), 0)

    def test_missing_pk_does_nothing(self):
        refresh_channel_or_group_stats("channel", 999999)
        self.assertEqual(ChannelMetric.objects.count(), 0)


class RefreshAllStatsTests(TestCase):
    def setUp(self):
        TelegramChannels.objects.create(channel_id="1", channel_name="C1")
        TelegramGroups.objects.create(group_id="2", group_name="G1")

    @patch("functions_kronyr.tasks.refresh_channel_or_group_stats.delay")
    def test_queues_task_for_every_channel_and_group(self, mock_delay):
        refresh_all_stats()
        self.assertEqual(mock_delay.call_count, 2)