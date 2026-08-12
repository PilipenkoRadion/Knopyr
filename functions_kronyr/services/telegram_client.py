import logging

from telethon.sync import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import SessionPasswordNeededError
from telethon.tl.types import Chat, Channel
from telethon.tl.functions.channels import GetFullChannelRequest
from telethon.tl.functions.messages import GetFullChatRequest
from django.conf import settings

from ..models import TelegramSession
from ..utils import identifier_for_telethon

logger = logging.getLogger(__name__)


class TelegramAnalyticsClient:

    def __init__(self, user):
        self.user = user
        self._session_obj, _ = TelegramSession.objects.get_or_create(owner=user)
        self.client = TelegramClient(
            StringSession(self._session_obj.session_string or ""),
            settings.TELEGRAM_API_ID,
            settings.TELEGRAM_API_HASH,
        )

    def _persist_session(self, is_authorized: bool | None = None):
        self._session_obj.session_string = self.client.session.save()
        if is_authorized is not None:
            self._session_obj.is_authorized = is_authorized
        self._session_obj.save(update_fields=["session_string", "is_authorized", "updated_at"])

    def is_authorized(self) -> bool:
        self.client.connect()
        try:
            authorized = self.client.is_user_authorized()
            if authorized != self._session_obj.is_authorized:
                self._persist_session(is_authorized=authorized)
            return authorized
        finally:
            self.client.disconnect()

    def send_code(self, phone: str) -> str:
        self.client.connect()
        try:
            sent = self.client.send_code_request(phone)
            self._persist_session()
            return sent.phone_code_hash
        finally:
            self.client.disconnect()

    def confirm_code(self, phone: str, code: str, phone_code_hash: str):
        self.client.connect()
        try:
            self.client.sign_in(phone=phone, code=code, phone_code_hash=phone_code_hash)
            self._persist_session(is_authorized=True)
            return {"status": "ok"}
        except SessionPasswordNeededError:
            self._persist_session(is_authorized=False)
            return {"status": "password_required"}
        finally:
            self.client.disconnect()

    def confirm_password(self, password: str):
        self.client.connect()
        try:
            self.client.sign_in(password=password)
            self._persist_session(is_authorized=True)
            return {"status": "ok"}
        finally:
            self.client.disconnect()

    def search_channel(self, identifier: str) -> dict | None:
        entity_ref = identifier_for_telethon(identifier)
        try:
            with self.client:
                entity = self.client.get_entity(entity_ref)
                messages = list(self.client.get_messages(entity, limit=30))

                is_group = isinstance(entity, Chat) or (
                    isinstance(entity, Channel) and getattr(entity, "megagroup", False)
                )

                if isinstance(entity, Chat):
                    full = self.client(GetFullChatRequest(entity.id))
                    participants_count = getattr(full.full_chat, "participants_count", None) or 0
                    about = getattr(full.full_chat, "about", None)
                    online_count = None
                else:
                    full = self.client(GetFullChannelRequest(entity))
                    participants_count = full.full_chat.participants_count or 0
                    about = full.full_chat.about
                    online_count = getattr(full.full_chat, "online_count", None)

                base = {
                    "channel_id": identifier,
                    "title": entity.title,
                    "is_group": is_group,
                    "subscribers": participants_count,
                    "description": about,
                    "posts_analyzed": len(messages),
                    "last_post_date": messages[0].date if messages else None,
                    "verified": getattr(entity, "verified", False),
                    "online_count": online_count,
                }

                if is_group:
                    unique_senders = {m.sender_id for m in messages if m.sender_id}
                    base.update({
                        "active_participants": len(unique_senders),
                        "messages_per_active_user": round(len(messages) / len(unique_senders), 1) if unique_senders else 0,
                    })
                else:
                    views_list = [m.views for m in messages if m.views]
                    forwards_list = [m.forwards for m in messages if m.forwards]
                    avg_views = round(sum(views_list) / len(views_list)) if views_list else 0
                    avg_forwards = round(sum(forwards_list) / len(forwards_list)) if forwards_list else 0
                    top_post = max(messages, key=lambda m: m.views or 0, default=None)
                    media_count = sum(1 for m in messages if m.media)

                    base.update({
                        "avg_views": avg_views,
                        "avg_forwards": avg_forwards,
                        "engagement_rate": round((avg_views / participants_count) * 100, 2) if avg_views and participants_count else 0,
                        "media_ratio": round((media_count / len(messages)) * 100, 1) if messages else 0,
                        "top_post_views": top_post.views if top_post else None,
                        "top_post_text": (top_post.message[:120] if top_post and top_post.message else None),
                    })

                self._persist_session()
                return base
        except ValueError:
            logger.warning(f"Chat not found: {identifier}")
            return None
        except Exception as e:
            logger.error(f"Error fetching chat {identifier}: {e}")
            raise