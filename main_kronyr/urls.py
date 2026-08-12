from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView
from django.contrib.auth.views import LogoutView

from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenBlacklistView,
)
from rest_framework.routers import DefaultRouter

from functions_kronyr.views import (
    KronyrLoginView,
    RegisterView,
    TelegramChannelViewSet,
    TelegramGroupViewSet,
)

router = DefaultRouter()
router.register(r"channels", TelegramChannelViewSet, basename="telegramchannels")
router.register(r"groups", TelegramGroupViewSet, basename="telegramgroups")

urlpatterns = [
    path('admin/', admin.site.urls),
    path('login/', KronyrLoginView.as_view(), name='login'),
    path('register/', RegisterView.as_view(), name='register'),
    path('logout/', LogoutView.as_view(next_page='login'), name='logout'),
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/token/logout/', TokenBlacklistView.as_view(), name='token_blacklist'),
    path('api/', include(router.urls)),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('', RedirectView.as_view(pattern_name='telegram_channels_list', permanent=False)),
    path('', include('functions_kronyr.urls')),
    path('i18n/', include('django.conf.urls.i18n')),
]