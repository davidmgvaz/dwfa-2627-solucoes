from django.urls import path
from rest_framework.routers import DefaultRouter

from .lab import (
    OrdersCursorViewSet,
    OrdersGroupByViewSet,
    OrdersNPlusOneViewSet,
    OrdersOffsetViewSet,
    OrdersPrefetchViewSet,
    OrdersRecentViewSet,
)
from .views import (
    CategoryViewSet,
    CustomerViewSet,
    OrderItemViewSet,
    OrdersReportView,
    OrderViewSet,
    PaymentViewSet,
    ProductViewSet,
    TaskStatusView,
)

router = DefaultRouter()
router.register("categories", CategoryViewSet)
router.register("products", ProductViewSet)
router.register("customers", CustomerViewSet)
router.register(
    "orders", OrderViewSet, basename="order"
)  # sem atributo queryset · no queryset attr
router.register("order-items", OrderItemViewSet, basename="orderitem")
router.register("payments", PaymentViewSet, basename="payment")
# Aula 09 — laboratório de performance (só gestores) · performance lab (managers only)
router.register("lab/orders-nplus1", OrdersNPlusOneViewSet, basename="lab-nplus1")
router.register("lab/orders-groupby", OrdersGroupByViewSet, basename="lab-groupby")
router.register("lab/orders-prefetch", OrdersPrefetchViewSet, basename="lab-prefetch")
router.register("lab/orders-recent", OrdersRecentViewSet, basename="lab-recent")
router.register("lab/orders-offset", OrdersOffsetViewSet, basename="lab-offset")
router.register("lab/orders-cursor", OrdersCursorViewSet, basename="lab-cursor")

urlpatterns = [
    # Ficha 05 — 202 Accepted + estado da tarefa · 202 Accepted + task status
    path("reports/orders/", OrdersReportView.as_view(), name="orders-report"),
    path("tasks/<str:task_id>/", TaskStatusView.as_view(), name="task-status"),
    *router.urls,
]
