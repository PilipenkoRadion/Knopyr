from django.db import models

from functions_kronyr.models import TelegramChannels, TelegramGroups


class ChannelMetric(models.Model):
    channel = models.ForeignKey(TelegramChannels, on_delete=models.CASCADE, related_name="metrics")
    subscribers = models.IntegerField(default=0)
    avg_views = models.IntegerField(default=0)
    avg_forwards = models.IntegerField(default=0)
    engagement_rate = models.FloatField(default=0)
    media_ratio = models.FloatField(default=0)
    posts_analyzed = models.IntegerField(default=0)
    collected_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-collected_at"]

    def __str__(self):
        return f"{self.channel.channel_name} — {self.collected_at:%d.%m.%Y %H:%M}"


class GroupMetric(models.Model):
    group = models.ForeignKey(TelegramGroups, on_delete=models.CASCADE, related_name="metrics")
    members = models.IntegerField(default=0)
    active_participants = models.IntegerField(default=0)
    messages_per_active_user = models.FloatField(default=0)
    messages_analyzed = models.IntegerField(default=0)
    collected_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-collected_at"]

    def __str__(self):
        return f"{self.group.group_name} — {self.collected_at:%d.%m.%Y %H:%M}"