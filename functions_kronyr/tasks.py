import logging

from celery import shared_task

from analytics.models import ChannelMetric, GroupMetric
from functions_kronyr.models import TelegramChannels, TelegramGroups
from functions_kronyr.services.telegram_client import TelegramAnalyticsClient

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def refresh_channel_or_group_stats(self, model_name: str, pk: int):
    if model_name == "channel":
        model = TelegramChannels
    elif model_name == "group":
        model = TelegramGroups
    else:
        logger.error("refresh_channel_or_group_stats: неизвестный model_name=%s", model_name)
        return

    try:
        obj = model.objects.get(pk=pk)
    except model.DoesNotExist:
        logger.error("refresh_channel_or_group_stats: %s pk=%s не найден", model_name, pk)
        return

    client = TelegramAnalyticsClient()
    identifier = obj.channel_id if model_name == "channel" else obj.group_id

    try:
        stats = client.search_channel(identifier)
    except Exception as exc:
        logger.error(
            "refresh_channel_or_group_stats: ошибка получения статистики для %s %s: %s",
            model_name, identifier, exc,
        )
        raise self.retry(exc=exc)

    if stats is None:
        logger.warning(
            "refresh_channel_or_group_stats: %s %s не найден в Telegram", model_name, identifier
        )
        return

    if stats["is_group"]:
        GroupMetric.objects.create(
            group=obj,
            members=stats.get("subscribers", 0),
            active_participants=stats.get("active_participants", 0),
            messages_per_active_user=stats.get("messages_per_active_user", 0),
            messages_analyzed=stats.get("posts_analyzed", 0),
        )
    else:
        ChannelMetric.objects.create(
            channel=obj,
            subscribers=stats.get("subscribers", 0),
            avg_views=stats.get("avg_views", 0),
            avg_forwards=stats.get("avg_forwards", 0),
            engagement_rate=stats.get("engagement_rate", 0),
            media_ratio=stats.get("media_ratio", 0),
            posts_analyzed=stats.get("posts_analyzed", 0),
        )

    logger.info(
        "refresh_channel_or_group_stats: метрики %s %s обновлены", model_name, identifier
    )


@shared_task
def refresh_all_stats():

    channel_ids = list(TelegramChannels.objects.values_list("pk", flat=True))
    group_ids = list(TelegramGroups.objects.values_list("pk", flat=True))

    for pk in channel_ids:
        refresh_channel_or_group_stats.delay("channel", pk)

    for pk in group_ids:
        refresh_channel_or_group_stats.delay("group", pk)

    logger.info(
        "refresh_all_stats: поставлено в очередь %d каналов и %d групп",
        len(channel_ids), len(group_ids),
    )