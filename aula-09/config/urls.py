from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import TokenRefreshView

from accounts.views import MeView, ThrottledTokenView
from core.views import health

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/v1/auth/token/", ThrottledTokenView.as_view(), name="token"),
    path("api/v1/auth/token/refresh/", TokenRefreshView.as_view(), name="refresh"),
    path("api/v1/me/", MeView.as_view(), name="me"),
    path("api/v1/", include("shop.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    # Aula 09 — GET /metrics para o Prometheus. O Nginx NÃO o encaminha: só se lê de dentro
    # da rede dos contentores. · The Nginx does NOT proxy it: readable only from inside.
    path("", include("django_prometheus.urls")),
]

if getattr(settings, "SILK", False):  # só em dev, com SILK=true · dev only
    urlpatterns.append(path("silk/", include("silk.urls", namespace="silk")))
