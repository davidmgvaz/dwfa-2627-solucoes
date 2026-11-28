"""`manage.py seed` — dados de demonstração, idempotente · demo data, idempotent.

PT: correr duas vezes dá o mesmo resultado — as factories usam `django_get_or_create`
em slug/sku/user e as encomendas são identificadas por um cliente fixo.
EN: running it twice yields the same state — factories use `django_get_or_create`
on slug/sku/user and the orders hang off fixed customers.
"""

from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import connection, transaction

from accounts.factories import UserFactory
from shop.factories import CategoryFactory, CustomerFactory, OrderItemFactory, ProductFactory
from shop.models import Order

CATEGORIES = ["lamps", "chairs", "tables", "rugs"]
CUSTOMERS = ["ana", "bruno", "carla"]
COLORS = ["red", "black", "white", "oak"]
# Ficha 05: atributos JSONB por categoria, sem esquema fixo · per-category JSONB attributes
ATTRIBUTES = {
    "lamps": lambda i: {
        "color": COLORS[(i // 4) % 4],
        "bulb": "E27",
        "watts": 40 + 20 * ((i // 4) % 3),
    },
    "chairs": lambda i: {
        "color": COLORS[(i // 4) % 4],
        "material": ["wood", "steel"][(i // 4) % 2],
    },
    "tables": lambda i: {
        "material": ["wood", "glass", "steel"][(i // 4) % 3],
        "seats": 2 + 2 * ((i // 4) % 3),
    },
    "rugs": lambda i: {"color": COLORS[(i // 4) % 4], "size": ["S", "M", "L"][(i // 4) % 3]},
}


# Aula 09 — volume para medir: tudo feito pela base de dados, com generate_series.
# 200 000 encomendas e 400 000 linhas em poucos segundos; o mesmo com o ORM, objeto a
# objeto, demoraria minutos. Estados: ~70% paid, ~29% cancelled, ~1% pending (as pendentes
# são poucas de propósito: é o caso em que um índice por estado mais ajuda).
# Aula 09 — volume to measure against: all done by the database, with generate_series.
# 200,000 orders and 400,000 lines in a few seconds; the ORM, object by object, would take
# minutes. Statuses: ~70% paid, ~29% cancelled, ~1% pending (few pending on purpose: that
# is where an index by status helps the most).
BIG_SQL = """
WITH new_orders AS (
    INSERT INTO shop_order (customer_id, status, created_at)
    SELECT (SELECT array_agg(id) FROM shop_customer)
               [1 + g %% (SELECT count(*) FROM shop_customer)],
           CASE WHEN g %% 100 = 0 THEN 'pending'
                WHEN g %% 100 < 30 THEN 'cancelled' ELSE 'paid' END,
           now() - (random() * interval '730 days')
    FROM generate_series(1, %(n)s) AS g
    RETURNING id
), numbered AS (
    SELECT id, row_number() OVER (ORDER BY sku) - 1 AS pos, price FROM shop_product
)
INSERT INTO shop_orderitem (order_id, product_id, quantity, unit_price)
SELECT o.id, p.id, 1 + (o.id + k) %% 3, p.price
FROM new_orders AS o
CROSS JOIN generate_series(0, 1) AS k
JOIN numbered AS p ON p.pos = (o.id + k * 7) %% (SELECT count(*) FROM shop_product)
"""


class Command(BaseCommand):
    help = "Seed demo data (idempotent)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--big",
            type=int,
            nargs="?",
            const=200_000,
            default=0,
            metavar="N",
            help="Aula 09: add N orders (default 200000) with two lines each, in SQL",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        self.seed_demo()
        if options["big"]:
            with connection.cursor() as cur:
                cur.execute(BIG_SQL, {"n": options["big"]})
                cur.execute("ANALYZE shop_order")
                cur.execute("ANALYZE shop_orderitem")
            self.stdout.write(
                self.style.SUCCESS(
                    f"seed --big: +{options['big']} orders ({Order.objects.count()} total)"
                )
            )

    def seed_demo(self):
        categories = [CategoryFactory(slug=slug, name=slug.capitalize()) for slug in CATEGORIES]
        products = []
        for i in range(40):
            category = categories[i % len(categories)]
            product = ProductFactory(sku=f"SKU-{i:05d}", category=category)
            product.attributes = ATTRIBUTES[category.slug](i)
            product.save(update_fields=["attributes"])
            products.append(product)
        customers = [
            CustomerFactory(user=UserFactory(username=name, email=f"{name}@example.com"))
            for name in CUSTOMERS
        ]
        # Aula 09: uma gestora de demonstração, para os endpoints de /lab/ e o ecrã de gestão
        # Aula 09: a demo manager, for the /lab/ endpoints and the management screen
        gestora = UserFactory(username="gestora", email="gestora@example.com")
        gestora.groups.add(Group.objects.get_or_create(name="gestores")[0])
        created = 0
        for customer in customers:
            # 10 encomendas por cliente, só na 1.ª vez · 10 orders per customer, first run only
            missing = 10 - customer.orders.count()
            for n in range(missing):
                order = Order.objects.create(customer=customer)
                for k in range(3):
                    OrderItemFactory(order=order, product=products[(n * 3 + k) % len(products)])
                created += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"seed: {len(categories)} categories, {len(products)} products, "
                f"{len(customers)} customers, {created} new orders "
                f"({Order.objects.count()} total)"
            )
        )
