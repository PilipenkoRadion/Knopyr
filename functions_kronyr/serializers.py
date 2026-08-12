from rest_framework import serializers

from analytics.models import ChannelMetric, GroupMetric

from .models import TelegramChannels, TelegramGroups


class ChannelMetricSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChannelMetric
        fields = [
            "id",
            "channel",
            "subscribers",
            "avg_views",
            "avg_forwards",
            "engagement_rate",
            "media_ratio",
            "posts_analyzed",
            "collected_at",
        ]
        read_only_fields = fields


class GroupMetricSerializer(serializers.ModelSerializer):
    class Meta:
        model = GroupMetric
        fields = [
            "id",
            "group",
            "members",
            "active_participants",
            "messages_per_active_user",
            "messages_analyzed",
            "collected_at",
        ]
        read_only_fields = fields


class TelegramChannelListSerializer(serializers.ModelSerializer):
    latest_subscribers = serializers.SerializerMethodField()

    class Meta:
        model = TelegramChannels
        fields = [
            "id",
            "channel_id",
            "channel_name",
            "channel_description",
            "latest_subscribers",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["channel_name", "channel_description", "created_at", "updated_at"]

    def get_latest_subscribers(self, obj):
        latest = obj.metrics.order_by("-collected_at").first()
        return latest.subscribers if latest else None


class TelegramChannelDetailSerializer(serializers.ModelSerializer):
    metrics = ChannelMetricSerializer(many=True, read_only=True)

    class Meta:
        model = TelegramChannels
        fields = [
            "id",
            "channel_id",
            "channel_name",
            "channel_description",
            "metrics",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["channel_name", "channel_description", "created_at", "updated_at"]


class TelegramChannelCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TelegramChannels
        fields = ["id", "channel_id"]


class TelegramGroupListSerializer(serializers.ModelSerializer):
    latest_members = serializers.SerializerMethodField()

    class Meta:
        model = TelegramGroups
        fields = [
            "id",
            "group_id",
            "group_name",
            "group_description",
            "latest_members",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["group_name", "group_description", "created_at", "updated_at"]

    def get_latest_members(self, obj):
        latest = obj.metrics.order_by("-collected_at").first()
        return latest.members if latest else None


class TelegramGroupDetailSerializer(serializers.ModelSerializer):
    metrics = GroupMetricSerializer(many=True, read_only=True)

    class Meta:
        model = TelegramGroups
        fields = [
            "id",
            "group_id",
            "group_name",
            "group_description",
            "metrics",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["group_name", "group_description", "created_at", "updated_at"]


class TelegramGroupCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TelegramGroups
        fields = ["id", "group_id"]