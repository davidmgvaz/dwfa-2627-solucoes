"""Aula 09 — o número de queries é um contrato · the query count is a contract.

PT: um teste de performance que não depende do relógio: conta queries. Se alguém tirar o
`prefetch_related`, o teste falha — antes de o utilizador dar por isso.
EN: a performance test that does not depend on the clock: it counts queries. If someone
removes the `prefetch_related`, the test fails — before any user notices.
"""

import json
import logging

import pytest
from django.urls import reverse

from shop.factories import OrderFactory, OrderItemFactory, ProductFactory
from shop.models import Order

from .conftest import as_

pytestmark = pytest.mark.django_db


def make_orders(n: int, lines: int = 3):
    products = [ProductFactory() for _ in range(lines)]
    for _ in range(n):
        order = OrderFactory()
        for product in products:
            OrderItemFactory(order=order, product=product)


def test_order_list_query_count_does_not_grow_with_the_page(actors, django_assert_num_queries):
    """5 encomendas ou 20: as mesmas queries · 5 orders or 20: the same queries."""
    api = as_(actors["gestor"])
    url = reverse("order-list")
    make_orders(5)
    api.get(url)  # aquece: a pertença ao grupo fica em cache no utilizador · warm-up
    # 1 COUNT da paginação · 1 encomendas (+cliente, +total) · 1 linhas (+produto)
    # 1 pagination COUNT · 1 orders (+customer, +total) · 1 lines (+product)
    with django_assert_num_queries(3):
        assert api.get(url).status_code == 200
    make_orders(15)
    with django_assert_num_queries(3):
        assert len(api.get(url).json()["results"]) == 20


def test_naive_endpoint_really_is_n_plus_one(actors, django_assert_max_num_queries):
    """O endpoint lento existe para ser medido · the slow endpoint exists to be measured."""
    api = as_(actors["gestor"])
    make_orders(10)
    with django_assert_max_num_queries(200) as captured:
        slow = api.get(reverse("lab-nplus1-list"))
    assert len(captured) > 50  # 10 encomendas → dezenas de queries · dozens of queries
    with django_assert_max_num_queries(4):
        fast = api.get(reverse("lab-prefetch-list"))
    # o mesmo conteúdo, a menos do formato do total · same content, bar the total's format
    assert [o["id"] for o in slow.json()["results"]] == [o["id"] for o in fast.json()["results"]]
    assert float(slow.json()["results"][0]["total"]) == float(fast.json()["results"][0]["total"])


def test_cursor_pagination_has_no_count_and_no_offset(actors, django_assert_num_queries):
    api = as_(actors["gestor"])
    make_orders(25, lines=1)
    with django_assert_num_queries(2):  # grupo + a página · group + the page
        body = api.get(reverse("lab-cursor-list")).json()
    assert "count" not in body and body["next"] and len(body["results"]) == 20
    assert len(api.get(body["next"]).json()["results"]) == 5


def test_lab_is_for_managers_only(actors):
    for name in [
        "lab-nplus1",
        "lab-groupby",
        "lab-prefetch",
        "lab-recent",
        "lab-offset",
        "lab-cursor",
    ]:
        assert as_(actors["customer"]).get(reverse(f"{name}-list")).status_code == 403
        assert as_(None).get(reverse(f"{name}-list")).status_code == 401


def test_recent_orders_filters_and_sorts(actors):
    make_orders(3, lines=1)
    Order.objects.filter(pk=Order.objects.first().pk).update(status=Order.Status.PAID)
    rows = as_(actors["gestor"]).get(reverse("lab-recent-list")).json()
    assert len(rows) == 2 and {r["status"] for r in rows} == {"pending"}
    assert rows[0]["created_at"] >= rows[1]["created_at"]


def test_every_request_is_logged_with_duration_and_query_count(actors, caplog):
    make_orders(2)
    with caplog.at_level(logging.INFO, logger="shop.request"):
        response = as_(actors["gestor"]).get(reverse("order-list"))
    record = next(r for r in caplog.records if r.name == "shop.request")
    assert record.view == "order-list" and record.status == 200 and record.method == "GET"
    assert record.db_queries == 4 and record.duration_ms >= record.db_ms >= 0
    assert record.user_id == actors["gestor"].pk
    assert response["X-Request-ID"] == record.request_id
    assert 'desc="4 queries"' in response["Server-Timing"]


def test_log_line_is_json_with_named_fields():
    from core.logs import JsonFormatter

    record = logging.makeLogRecord(
        {"name": "shop.request", "levelname": "INFO", "msg": "request", "status": 200, "view": "x"}
    )
    event = json.loads(JsonFormatter().format(record))
    assert event["event"] == "request" and event["status"] == 200 and event["view"] == "x"
    assert event["level"] == "INFO" and event["ts"].endswith("+00:00")


def test_health_check_is_not_logged(client, caplog):
    with caplog.at_level(logging.INFO, logger="shop.request"):
        assert client.get("/api/health/").status_code == 200
    assert not [r for r in caplog.records if r.name == "shop.request"]


def test_metrics_endpoint_exposes_technical_and_business_metrics(actors, client):
    from shop.services import pay_order

    make_orders(1)
    as_(actors["gestor"]).get(reverse("order-list"))
    body = client.get("/metrics").content.decode()
    assert "django_http_requests_latency_seconds_by_view_method_bucket" in body
    assert 'shop_request_db_queries_bucket{le="5.0",view="order-list"}' in body
    assert "shop_orders_paid_total" in body
    assert callable(pay_order)


def test_paying_an_order_counts_once_and_only_after_commit(
    actors, django_capture_on_commit_callbacks
):
    from core.metrics import ORDERS_PAID
    from shop.services import pay_order

    make_orders(1)
    before = ORDERS_PAID.labels(method="card")._value.get()
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        pay_order(Order.objects.first())
        assert ORDERS_PAID.labels(method="card")._value.get() == before  # ainda não · not yet
    for callback in callbacks:
        callback()
    assert ORDERS_PAID.labels(method="card")._value.get() == before + 1
