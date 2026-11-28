"""Métricas próprias · custom metrics (Aula 09).

PT: o django-prometheus dá as métricas técnicas (pedidos, latência, respostas por código).
As de negócio são nossas — três linhas cada. Nomes: `<app>_<o quê>_<unidade>`, contadores
acabam em `_total`; etiquetas com POUCOS valores possíveis (método de pagamento sim, id do
cliente nunca: cada valor novo é uma série temporal nova).
EN: django-prometheus provides the technical metrics (requests, latency, responses by
status). Business metrics are ours — three lines each. Names: `<app>_<what>_<unit>`,
counters end in `_total`; labels with FEW possible values (payment method yes, customer
id never: every new value is a new time series).
"""

from prometheus_client import Counter, Histogram

ORDERS_PAID = Counter("shop_orders_paid_total", "Orders paid", ["method"])
ORDER_AMOUNT = Counter("shop_orders_paid_amount_total", "Amount paid, in euros")
REQUEST_DB_QUERIES = Histogram(
    "shop_request_db_queries",
    "Database queries per request",
    ["view"],
    buckets=(1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233),
)
