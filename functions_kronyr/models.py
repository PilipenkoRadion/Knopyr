from django.conf import settings
from django.db import models


class TelegramChannels(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="telegram_channels",
    )
    channel_id = models.CharField(max_length=50, db_index=True)
    channel_name = models.CharField(max_length=200)
    channel_description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "channel_id"], name="unique_channel_per_owner"
            )
        ]

    def __str__(self):
        return self.channel_name


class TelegramGroups(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="telegram_groups",
    )
    group_id = models.CharField(max_length=50, db_index=True)
    group_name = models.CharField(max_length=200)
    group_description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "group_id"], name="unique_group_per_owner"
            )
        ]

    def __str__(self):
        return self.group_name


class TelegramSession(models.Model):
    """Отдельная Telegram-сессия для каждого пользователя Kronyr."""

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="telegram_session",
    )
    session_string = models.TextField(blank=True, default="")
    is_authorized = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Telegram-сессия {self.owner}"