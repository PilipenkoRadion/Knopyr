from django.test import TestCase

from analytics.models import ChannelMetric, GroupMetric
from functions_kronyr.models import TelegramChannels, TelegramGroups


class ChannelMetricModelTests(TestCase):
    def setUp(self):
        self.channel = TelegramChannels.objects.create(
            channel_id="@c1", channel_name="Channel One"
        )

    def test_create_with_defaults(self):
        metric = ChannelMetric.objects.create(channel=self.channel)
        self.assertEqual(metric.subscribers, 0)
        self.assertEqual(metric.avg_views, 0)
        self.assertEqual(metric.avg_forwards, 0)
        self.assertEqual(metric.engagement_rate, 0)
        self.assertEqual(metric.media_ratio, 0)
        self.assertEqual(metric.posts_analyzed, 0)
        self.assertIsNotNone(metric.collected_at)

    def test_str_contains_channel_name(self):
        metric = ChannelMetric.objects.create(channel=self.channel, subscribers=100)
        self.assertIn("Channel One", str(metric))

    def test_related_name_metrics(self):
        ChannelMetric.objects.create(channel=self.channel, subscribers=50)
        ChannelMetric.objects.create(channel=self.channel, subscribers=60)
        self.assertEqual(self.channel.metrics.count(), 2)

    def test_ordering_is_newest_first(self):
        first = ChannelMetric.objects.create(channel=self.channel, subscribers=10)
        second = ChannelMetric.objects.create(channel=self.channel, subscribers=20)
        metrics = list(self.channel.metrics.all())
        self.assertEqual(metrics[0], second)
        self.assertEqual(metrics[1], first)

    def test_cascade_delete(self):
        ChannelMetric.objects.create(channel=self.channel, subscribers=10)
        self.channel.delete()
        self.assertEqual(ChannelMetric.objects.count(), 0)


class GroupMetricModelTests(TestCase):
    def setUp(self):
        self.group = TelegramGroups.objects.create(group_id="@g1", group_name="Group One")

    def test_create_with_defaults(self):
        metric = GroupMetric.objects.create(group=self.group)
        self.assertEqual(metric.members, 0)
        self.assertEqual(metric.active_participants, 0)
        self.assertEqual(metric.messages_per_active_user, 0)
        self.assertEqual(metric.messages_analyzed, 0)

    def test_str_contains_group_name(self):
        metric = GroupMetric.objects.create(group=self.group, members=40)
        self.assertIn("Group One", str(metric))

    def test_related_name_metrics(self):
        GroupMetric.objects.create(group=self.group, members=5)
        GroupMetric.objects.create(group=self.group, members=15)
        self.assertEqual(self.group.metrics.count(), 2)

    def test_ordering_is_newest_first(self):
        first = GroupMetric.objects.create(group=self.group, members=1)
        second = GroupMetric.objects.create(group=self.group, members=2)
        metrics = list(self.group.metrics.all())
        self.assertEqual(metrics[0], second)
        self.assertEqual(metrics[1], first)

    def test_cascade_delete(self):
        GroupMetric.objects.create(group=self.group, members=5)
        self.group.delete()
        self.assertEqual(GroupMetric.objects.count(), 0)