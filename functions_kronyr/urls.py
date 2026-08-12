from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.KronyrLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(next_page="login"), name="logout"),
    path("register/", views.RegisterView.as_view(), name="register"),
    path("telegram/phone/", views.TelegramAuthPhoneView.as_view(), name="telegram_auth_phone"),
    path("telegram/code/", views.TelegramAuthCodeView.as_view(), name="telegram_auth_code"),
    path("telegram/password/", views.TelegramAuthPasswordView.as_view(), name="telegram_auth_password"),
    path("channels/", views.TelegramChannelListView.as_view(), name="telegram_channels_list"),
    path("channels/add/", views.TelegramChannelCreateView.as_view(), name="telegram_channel_add"),
    path("channels/<int:pk>/", views.TelegramChannelDetailView.as_view(), name="telegram_channel_detail"),
    path("channels/<int:pk>/refresh/", views.RefreshChannelStatsView.as_view(), name="telegram_channel_refresh"),
    path("groups/", views.TelegramGroupListView.as_view(), name="telegram_groups_list"),
    path("groups/add/", views.TelegramGroupCreateView.as_view(), name="telegram_group_add"),
    path("groups/<int:pk>/", views.TelegramGroupDetailView.as_view(), name="telegram_group_detail"),
    path("groups/<int:pk>/refresh/", views.RefreshGroupStatsView.as_view(), name="telegram_group_refresh"),
    path("search/", views.TelegramChannelSearchView.as_view(), name="telegram_channel_search"),
]