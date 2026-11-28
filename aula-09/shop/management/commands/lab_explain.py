"""`manage.py lab_explain [--status pending]` — o plano da query do problema 2.

PT: `QuerySet.explain(analyze=True)` corre a query e devolve o plano com tempos reais.
EN: `QuerySet.explain(analyze=True)` runs the query and returns the plan with real timings.
"""

from django.core.management.base import BaseCommand

from shop.lab import recent_orders
from shop.models import Order


class Command(BaseCommand):
    help = "EXPLAIN ANALYZE of the 'latest orders in a status' query"

    def add_arguments(self, parser):
        parser.add_argument("--status", default=Order.Status.PENDING)

    def handle(self, *args, **options):
        qs = recent_orders(options["status"])
        self.stdout.write(str(qs.query) + "\n\n")
        self.stdout.write(qs.explain(analyze=True, buffers=True))
