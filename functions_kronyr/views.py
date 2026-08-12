import logging

from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, FormView, ListView

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import IsAnalyticsManager
from analytics.models import ChannelMetric, GroupMetric

from .forms import (
    ChannelAddForm,
    ChannelSearchForm,
    CodeForm,
    GroupAddForm,
    PasswordForm,
    PhoneForm,
    RegisterForm,
)
from .models import TelegramChannels, TelegramGroups
from .serializers import (
    TelegramChannelCreateSerializer,
    TelegramChannelDetailSerializer,
    TelegramChannelListSerializer,
    TelegramGroupCreateSerializer,
    TelegramGroupDetailSerializer,
    TelegramGroupListSerializer,
)
from .services.telegram_client import TelegramAnalyticsClient

logger = logging.getLogger(__name__)


class BaseChannelView(LoginRequiredMixin):
    model = TelegramChannels
    login_url = "login"


# ---------------------------------------------------------------------------
# Auth (django users)
# ---------------------------------------------------------------------------

class KronyrLoginView(LoginView):
    template_name = "registration/login.html"

    def get_success_url(self):
        client = TelegramAnalyticsClient(user=self.request.user)
        if not client.is_authorized():
            return reverse_lazy("telegram_auth_phone")
        return reverse_lazy("telegram_channels_list")


class RegisterView(FormView):
    form_class = RegisterForm
    template_name = "registration/register.html"

    def form_valid(self, form):
        user = form.save()
        auth_login(self.request, user)
        client = TelegramAnalyticsClient(user=user)
        if not client.is_authorized():
            return redirect("telegram_auth_phone")
        return redirect("telegram_channels_list")


# ---------------------------------------------------------------------------
# Lists
# ---------------------------------------------------------------------------

class TelegramChannelListView(BaseChannelView, ListView):
    template_name = "telegram_channel_list.html"
    context_object_name = "channels"
    paginate_by = 50

    def get_queryset(self):
        return TelegramChannels.objects.filter(owner=self.request.user)


class TelegramGroupListView(LoginRequiredMixin, ListView):
    model = TelegramGroups
    template_name = "telegram_group_list.html"
    context_object_name = "groups"
    paginate_by = 50
    login_url = "login"

    def get_queryset(self):
        return TelegramGroups.objects.filter(owner=self.request.user)


# ---------------------------------------------------------------------------
# Snapshot helper (used by the "refresh" views)
# ---------------------------------------------------------------------------

def _save_snapshot(user, identifier, channel_obj=None, group_obj=None):
    """Fetch fresh data from Telegram and store a new metric snapshot.

    Raises ValidationError with a human-readable message on any failure so
    callers can surface it to the user instead of failing silently.
    """
    client = TelegramAnalyticsClient(user=user)
    if not client.is_authorized():
        raise ValidationError("Telegram-аккаунт не авторизован. Пройдите авторизацию заново.")

    try:
        result = client.search_channel(identifier)
    except Exception as e:
        logger.error(f"Snapshot fetch failed for {identifier}: {e}")
        raise ValidationError(f"Не удалось получить данные из Telegram: {e}")

    if not result:
        raise ValidationError("Канал/группа не найдены в Telegram. Проверьте ID/username.")

    if result["is_group"] and group_obj:
        GroupMetric.objects.create(
            group=group_obj,
            members=result["subscribers"],
            active_participants=result.get("active_participants", 0),
            messages_per_active_user=result.get("messages_per_active_user", 0),
            messages_analyzed=result["posts_analyzed"],
        )
    elif not result["is_group"] and channel_obj:
        ChannelMetric.objects.create(
            channel=channel_obj,
            subscribers=result["subscribers"],
            avg_views=result.get("avg_views", 0),
            avg_forwards=result.get("avg_forwards", 0),
            engagement_rate=result.get("engagement_rate", 0),
            media_ratio=result.get("media_ratio", 0),
            posts_analyzed=result["posts_analyzed"],
        )
    return result


# ---------------------------------------------------------------------------
# Create (add) views — auto-populate name/description from Telegram
# ---------------------------------------------------------------------------

class TelegramChannelCreateView(BaseChannelView, CreateView):
    form_class = ChannelAddForm
    template_name = "telegram_channel_form.html"
    success_url = reverse_lazy("telegram_channels_list")

    def get_initial(self):
        initial = super().get_initial()
        prefill = self.request.GET.get("channel_id")
        if prefill:
            initial["channel_id"] = prefill
        return initial

    def form_valid(self, form):
        client = TelegramAnalyticsClient(user=self.request.user)
        if not client.is_authorized():
            messages.error(self.request, "Сначала авторизуйте Telegram-аккаунт.")
            return redirect("telegram_auth_phone")

        identifier = form.cleaned_data["channel_id"]

        if TelegramChannels.objects.filter(owner=self.request.user, channel_id=identifier).exists():
            form.add_error("channel_id", "Этот канал уже есть в вашем списке.")
            return self.form_invalid(form)

        try:
            result = client.search_channel(identifier)
        except Exception as e:
            form.add_error("channel_id", f"Ошибка Telegram API: {e}")
            return self.form_invalid(form)

        if not result:
            form.add_error("channel_id", "Канал не найден в Telegram.")
            return self.form_invalid(form)

        if result["is_group"]:
            form.add_error(
                "channel_id",
                "Это группа/чат, а не канал. Добавьте её на странице «Группы».",
            )
            return self.form_invalid(form)

        self.object = form.save(commit=False)
        self.object.owner = self.request.user
        self.object.channel_id = identifier
        self.object.channel_name = result["title"]
        self.object.channel_description = result.get("description") or ""
        self.object.save()

        ChannelMetric.objects.create(
            channel=self.object,
            subscribers=result["subscribers"],
            avg_views=result.get("avg_views", 0),
            avg_forwards=result.get("avg_forwards", 0),
            engagement_rate=result.get("engagement_rate", 0),
            media_ratio=result.get("media_ratio", 0),
            posts_analyzed=result["posts_analyzed"],
        )
        messages.success(self.request, f"Канал «{self.object.channel_name}» добавлен.")
        return redirect(self.get_success_url())


class TelegramGroupCreateView(LoginRequiredMixin, CreateView):
    model = TelegramGroups
    form_class = GroupAddForm
    template_name = "telegram_group_form.html"
    success_url = reverse_lazy("telegram_groups_list")
    login_url = "login"

    def get_initial(self):
        initial = super().get_initial()
        prefill = self.request.GET.get("group_id")
        if prefill:
            initial["group_id"] = prefill
        return initial

    def form_valid(self, form):
        client = TelegramAnalyticsClient(user=self.request.user)
        if not client.is_authorized():
            messages.error(self.request, "Сначала авторизуйте Telegram-аккаунт.")
            return redirect("telegram_auth_phone")

        identifier = form.cleaned_data["group_id"]

        if TelegramGroups.objects.filter(owner=self.request.user, group_id=identifier).exists():
            form.add_error("group_id", "Эта группа уже есть в вашем списке.")
            return self.form_invalid(form)

        try:
            result = client.search_channel(identifier)
        except Exception as e:
            form.add_error("group_id", f"Ошибка Telegram API: {e}")
            return self.form_invalid(form)

        if not result:
            form.add_error("group_id", "Группа не найдена в Telegram.")
            return self.form_invalid(form)

        if not result["is_group"]:
            form.add_error(
                "group_id",
                "Это канал, а не группа/чат. Добавьте его на странице «Каналы».",
            )
            return self.form_invalid(form)

        self.object = form.save(commit=False)
        self.object.owner = self.request.user
        self.object.group_id = identifier
        self.object.group_name = result["title"]
        self.object.group_description = result.get("description") or ""
        self.object.save()

        GroupMetric.objects.create(
            group=self.object,
            members=result["subscribers"],
            active_participants=result.get("active_participants", 0),
            messages_per_active_user=result.get("messages_per_active_user", 0),
            messages_analyzed=result["posts_analyzed"],
        )
        messages.success(self.request, f"Группа «{self.object.group_name}» добавлена.")
        return redirect(self.get_success_url())


# ---------------------------------------------------------------------------
# Detail views (+ charts)
# ---------------------------------------------------------------------------

class TelegramChannelDetailView(LoginRequiredMixin, DetailView):
    model = TelegramChannels
    template_name = "telegram_channel_detail.html"
    context_object_name = "channel"
    login_url = "login"

    def get_queryset(self):
        return TelegramChannels.objects.filter(owner=self.request.user)

    def get_context_data(self, **kwargs):
        import json

        context = super().get_context_data(**kwargs)
        metrics = self.object.metrics.order_by("collected_at")
        context["metrics"] = metrics
        context["latest"] = metrics.last()
        context["chart_labels"] = json.dumps([m.collected_at.strftime("%d.%m %H:%M") for m in metrics])
        context["chart_subscribers"] = json.dumps([m.subscribers for m in metrics])
        context["chart_avg_views"] = json.dumps([m.avg_views for m in metrics])
        context["chart_engagement"] = json.dumps([m.engagement_rate for m in metrics])
        return context


class TelegramGroupDetailView(LoginRequiredMixin, DetailView):
    model = TelegramGroups
    template_name = "telegram_group_detail.html"
    context_object_name = "group"
    login_url = "login"

    def get_queryset(self):
        return TelegramGroups.objects.filter(owner=self.request.user)

    def get_context_data(self, **kwargs):
        import json

        context = super().get_context_data(**kwargs)
        metrics = self.object.metrics.order_by("collected_at")
        context["metrics"] = metrics
        context["latest"] = metrics.last()
        context["chart_labels"] = json.dumps([m.collected_at.strftime("%d.%m %H:%M") for m in metrics])
        context["chart_members"] = json.dumps([m.members for m in metrics])
        context["chart_active"] = json.dumps([m.active_participants for m in metrics])
        return context


# ---------------------------------------------------------------------------
# Refresh stats (this is what makes the charts actually have more than 1 point)
# ---------------------------------------------------------------------------

class RefreshChannelStatsView(LoginRequiredMixin, View):
    login_url = "login"

    def post(self, request, pk):
        channel = get_object_or_404(TelegramChannels, pk=pk, owner=request.user)
        try:
            result = _save_snapshot(request.user, channel.channel_id, channel_obj=channel)
            channel.channel_name = result["title"]
            channel.channel_description = result.get("description") or channel.channel_description
            channel.save(update_fields=["channel_name", "channel_description", "updated_at"])
            messages.success(request, "Статистика обновлена.")
        except ValidationError as e:
            messages.error(request, str(e))
        return redirect("telegram_channel_detail", pk=pk)


class RefreshGroupStatsView(LoginRequiredMixin, View):
    login_url = "login"

    def post(self, request, pk):
        group = get_object_or_404(TelegramGroups, pk=pk, owner=request.user)
        try:
            result = _save_snapshot(request.user, group.group_id, group_obj=group)
            group.group_name = result["title"]
            group.group_description = result.get("description") or group.group_description
            group.save(update_fields=["group_name", "group_description", "updated_at"])
            messages.success(request, "Статистика обновлена.")
        except ValidationError as e:
            messages.error(request, str(e))
        return redirect("telegram_group_detail", pk=pk)


# ---------------------------------------------------------------------------
# Search (Telegram only for now — built so YouTube/sites can plug in later)
# ---------------------------------------------------------------------------

class TelegramChannelSearchView(LoginRequiredMixin, FormView):
    form_class = ChannelSearchForm
    template_name = "telegram_channel_search.html"
    login_url = "login"

    def form_valid(self, form):
        search_query = form.cleaned_data["search_query"]
        client = TelegramAnalyticsClient(user=self.request.user)

        if not client.is_authorized():
            return redirect("telegram_auth_phone")

        result = None
        try:
            result = client.search_channel(search_query)
        except Exception as e:
            logger.error(f"Search failed for {search_query}: {e}")
            messages.error(self.request, f"Ошибка при обращении к Telegram: {e}")

        return self.render_to_response(
            self.get_context_data(form=form, result=result, searched=True)
        )


# ---------------------------------------------------------------------------
# Telegram account auth (one session PER USER now)
# ---------------------------------------------------------------------------

class TelegramAuthPhoneView(LoginRequiredMixin, FormView):
    form_class = PhoneForm
    template_name = "telegram_auth_phone.html"
    login_url = "login"

    def form_valid(self, form):
        phone = form.cleaned_data["phone"]
        client = TelegramAnalyticsClient(user=self.request.user)
        try:
            phone_code_hash = client.send_code(phone)
        except Exception as e:
            messages.error(self.request, f"Не удалось отправить код: {e}")
            return self.form_invalid(form)
        self.request.session["tg_phone"] = phone
        self.request.session["tg_phone_code_hash"] = phone_code_hash
        return redirect("telegram_auth_code")


class TelegramAuthCodeView(LoginRequiredMixin, FormView):
    form_class = CodeForm
    template_name = "telegram_auth_code.html"
    login_url = "login"

    def form_valid(self, form):
        code = form.cleaned_data["code"]
        phone = self.request.session.get("tg_phone")
        phone_code_hash = self.request.session.get("tg_phone_code_hash")

        if not phone or not phone_code_hash:
            messages.error(self.request, "Сессия авторизации истекла, начните заново.")
            return redirect("telegram_auth_phone")

        client = TelegramAnalyticsClient(user=self.request.user)
        try:
            result = client.confirm_code(phone, code, phone_code_hash)
        except Exception as e:
            messages.error(self.request, f"Неверный код: {e}")
            return self.form_invalid(form)

        if result["status"] == "password_required":
            return redirect("telegram_auth_password")

        messages.success(self.request, "Telegram-аккаунт подключён.")
        return redirect("telegram_channels_list")


class TelegramAuthPasswordView(LoginRequiredMixin, FormView):
    form_class = PasswordForm
    template_name = "telegram_auth_password.html"
    login_url = "login"

    def form_valid(self, form):
        password = form.cleaned_data["password"]
        client = TelegramAnalyticsClient(user=self.request.user)
        try:
            client.confirm_password(password)
        except Exception as e:
            messages.error(self.request, f"Неверный пароль: {e}")
            return self.form_invalid(form)
        messages.success(self.request, "Telegram-аккаунт подключён.")
        return redirect("telegram_channels_list")


# ---------------------------------------------------------------------------
# DRF API (JWT-protected REST endpoints)
# ---------------------------------------------------------------------------

class TelegramChannelViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAnalyticsManager]
    throttle_scope = "telegram_lookup"
    pagination_class = None  # tests expect a plain list, not a paginated envelope
    http_method_names = ["get", "post", "delete", "head", "options"]  # без PUT/PATCH — правка только через refresh

    def get_queryset(self):
        return TelegramChannels.objects.filter(owner=self.request.user)

    def get_serializer_class(self):
        if self.action == "list":
            return TelegramChannelListSerializer
        if self.action == "create":
            return TelegramChannelCreateSerializer
        return TelegramChannelDetailSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["channel_id"]

        if TelegramChannels.objects.filter(owner=request.user, channel_id=identifier).exists():
            return Response(
                {"detail": "Этот канал уже есть в вашем списке."},
                status=status.HTTP_409_CONFLICT,
            )

        client = TelegramAnalyticsClient(user=request.user)
        if not client.is_authorized():
            return Response(
                {"detail": "Telegram-аккаунт не авторизован."},
                status=status.HTTP_409_CONFLICT,
            )

        try:
            result = client.search_channel(identifier)
        except Exception as e:
            logger.error(f"[API] Snapshot fetch failed for {identifier}: {e}")
            return Response({"detail": f"Ошибка Telegram API: {e}"}, status=status.HTTP_502_BAD_GATEWAY)

        if not result:
            return Response({"detail": "Канал не найден в Telegram."}, status=status.HTTP_404_NOT_FOUND)
        if result["is_group"]:
            return Response(
                {"detail": "Это группа/чат, а не канал."}, status=status.HTTP_400_BAD_REQUEST
            )

        channel = TelegramChannels.objects.create(
            owner=request.user,
            channel_id=identifier,
            channel_name=result["title"],
            channel_description=result.get("description") or "",
        )
        ChannelMetric.objects.create(
            channel=channel,
            subscribers=result["subscribers"],
            avg_views=result.get("avg_views", 0),
            avg_forwards=result.get("avg_forwards", 0),
            engagement_rate=result.get("engagement_rate", 0),
            media_ratio=result.get("media_ratio", 0),
            posts_analyzed=result["posts_analyzed"],
        )
        out = TelegramChannelDetailSerializer(channel)
        return Response(out.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def refresh(self, request, pk=None):
        channel = self.get_object()
        try:
            result = _save_snapshot(request.user, channel.channel_id, channel_obj=channel)
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_502_BAD_GATEWAY)

        channel.channel_name = result["title"]
        channel.channel_description = result.get("description") or channel.channel_description
        channel.save(update_fields=["channel_name", "channel_description", "updated_at"])
        return Response(TelegramChannelDetailSerializer(channel).data)


class TelegramGroupViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAnalyticsManager]
    throttle_scope = "telegram_lookup"
    pagination_class = None  # tests expect a plain list, not a paginated envelope
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        return TelegramGroups.objects.filter(owner=self.request.user)

    def get_serializer_class(self):
        if self.action == "list":
            return TelegramGroupListSerializer
        if self.action == "create":
            return TelegramGroupCreateSerializer
        return TelegramGroupDetailSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["group_id"]

        if TelegramGroups.objects.filter(owner=request.user, group_id=identifier).exists():
            return Response(
                {"detail": "Эта группа уже есть в вашем списке."},
                status=status.HTTP_409_CONFLICT,
            )

        client = TelegramAnalyticsClient(user=request.user)
        if not client.is_authorized():
            return Response(
                {"detail": "Telegram-аккаунт не авторизован."},
                status=status.HTTP_409_CONFLICT,
            )

        try:
            result = client.search_channel(identifier)
        except Exception as e:
            logger.error(f"[API] Snapshot fetch failed for {identifier}: {e}")
            return Response({"detail": f"Ошибка Telegram API: {e}"}, status=status.HTTP_502_BAD_GATEWAY)

        if not result:
            return Response({"detail": "Группа не найдена в Telegram."}, status=status.HTTP_404_NOT_FOUND)
        if not result["is_group"]:
            return Response(
                {"detail": "Это канал, а не группа/чат."}, status=status.HTTP_400_BAD_REQUEST
            )

        group = TelegramGroups.objects.create(
            owner=request.user,
            group_id=identifier,
            group_name=result["title"],
            group_description=result.get("description") or "",
        )
        GroupMetric.objects.create(
            group=group,
            members=result["subscribers"],
            active_participants=result.get("active_participants", 0),
            messages_per_active_user=result.get("messages_per_active_user", 0),
            messages_analyzed=result["posts_analyzed"],
        )
        out = TelegramGroupDetailSerializer(group)
        return Response(out.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def refresh(self, request, pk=None):
        group = self.get_object()
        try:
            result = _save_snapshot(request.user, group.group_id, group_obj=group)
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_502_BAD_GATEWAY)

        group.group_name = result["title"]
        group.group_description = result.get("description") or group.group_description
        group.save(update_fields=["group_name", "group_description", "updated_at"])
        return Response(TelegramGroupDetailSerializer(group).data)