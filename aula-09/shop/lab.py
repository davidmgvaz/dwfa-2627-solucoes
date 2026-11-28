"""Aula 09 — laboratório de performance · performance lab.

PT: três problemas plantados, cada um ao lado da sua correção. Nada disto é para copiar:
é para MEDIR. Com o `seed` normal (30 encomendas) nenhum se nota; com `seed --big` veem-se
todos. Só gestores (os endpoints listam encomendas de toda a gente).
EN: three planted problems, each next to its fix. None of this is meant to be copied: it
is meant to be MEASURED. With the regular `seed` (30 orders) none of them shows; with
`seed --big` all of them do. Managers only (the endpoints list everyone's orders).

  problema · problem                    lento · slow                 corrigido · fixed
  1  N+1 no serializer                  /lab/orders-nplus1/          /lab/orders-prefetch/
     (e a correção que piora · and the fix that makes it worse: /lab/orders-groupby/)
  2  filtro + ordenação sem índice      /lab/orders-recent/  (antes e depois da migração 0004)
  3  paginação por OFFSET + COUNT(*)    /lab/orders-offset/?page=N   /lab/orders-cursor/
"""

from django.db.models import F, Prefetch, Sum
from rest_framework import serializers, viewsets
from rest_framework.pagination import CursorPagination, PageNumberPagination

from .models import LINE_TOTAL, Order, OrderItem, order_total_subquery
from .permissions import IsGestor
from .serializers import OrderSerializer


# --- 1 · N+1 ---------------------------------------------------------------------------
class NaiveOrderSerializer(OrderSerializer):
    """O total calculado em Python, linha a linha · the total computed in Python, row by row."""

    total = serializers.SerializerMethodField()

    def get_total(self, order) -> str:
        return str(sum(item.quantity * item.unit_price for item in order.items.all()))


class NaiveItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = OrderItem
        fields = ["id", "product", "product_name", "quantity", "unit_price"]


class NPlusOneOrderSerializer(NaiveOrderSerializer):
    items = NaiveItemSerializer(many=True, read_only=True)


class OrdersNPlusOneViewSet(viewsets.ReadOnlyModelViewSet):
    """LENTO · SLOW — `Order.objects.all()` e o serializer vai buscar o resto.

    Por encomenda: o cliente, o utilizador, as linhas (duas vezes: `items` e `total`) e o
    produto de cada linha. 20 encomendas por página → mais de 100 queries.
    Per order: the customer, the user, the lines (twice: `items` and `total`) and each
    line's product. 20 orders per page → over 100 queries.
    """

    queryset = Order.objects.order_by("-id")
    serializer_class = NPlusOneOrderSerializer
    permission_classes = [IsGestor]
    schema = None  # fora do OpenAPI: não é API do produto · not part of the product API
    filter_backends = []


class OrdersGroupByViewSet(OrdersNPlusOneViewSet):
    """MENOS QUERIES, MAIS LENTO · FEWER QUERIES, SLOWER — a primeira «correção».

    `select_related` + `prefetch_related` acabam com o N+1: 4 queries em vez de 120. Mas o
    total vem de `annotate(Sum(...))`: JOIN e GROUP BY sobre todas as encomendas, em cada
    página. Era o que `/orders/` fazia desde a Ficha 02, e com 30 encomendas ninguém via.
    `select_related` + `prefetch_related` end the N+1: 4 queries instead of 120. But the
    total comes from `annotate(Sum(...))`: a JOIN and GROUP BY over every order, on every
    page. `/orders/` did this since Ficha 02, and with 30 orders nobody could tell.
    """

    serializer_class = OrderSerializer
    total = staticmethod(lambda: Sum(LINE_TOTAL))

    def get_queryset(self):
        items = OrderItem.objects.select_related("product").annotate(
            line_total=F("quantity") * F("unit_price")
        )
        return (
            Order.objects.select_related("customer__user")
            .prefetch_related(Prefetch("items", queryset=items))
            .annotate(total=self.total())
            .order_by("-id")
        )


class OrdersPrefetchViewSet(OrdersGroupByViewSet):
    """CORRIGIDO · FIXED — o mesmo JSON, 4 queries, e o total só das 20 linhas da página.

    `select_related` para as FK (um JOIN), `prefetch_related` para o lado «muitos» (uma
    query com `IN`) e o total numa subquery correlacionada (`order_total_subquery`).
    `select_related` for FKs (a JOIN), `prefetch_related` for the "many" side (one `IN`
    query) and the total in a correlated subquery (`order_total_subquery`).
    """

    total = staticmethod(order_total_subquery)


# --- 2 · índice · index ----------------------------------------------------------------
class OrderRowSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ["id", "customer", "status", "created_at"]


def recent_orders(status: str = Order.Status.PENDING):
    """As 20 encomendas mais recentes num estado · the 20 most recent orders in a status.

    Sem a migração 0004 o PostgreSQL lê a tabela toda e ordena; com o índice
    `(status, created_at DESC)` lê 20 entradas do índice. `manage.py lab_explain` mostra o plano.
    Without migration 0004 PostgreSQL reads the whole table and sorts; with the index it
    reads 20 index entries. `manage.py lab_explain` prints the plan.
    """
    return Order.objects.filter(status=status).order_by("-created_at")[:20]


class OrdersRecentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = OrderRowSerializer
    permission_classes = [IsGestor]
    schema = None  # fora do OpenAPI: não é API do produto · not part of the product API
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        status = self.request.query_params.get("status", Order.Status.PENDING)
        if self.action == "list":
            return recent_orders(status)
        return Order.objects.all()


# --- 3 · paginação · pagination ---------------------------------------------------------
class OrdersOffsetViewSet(viewsets.ReadOnlyModelViewSet):
    """LENTO nas páginas fundas · SLOW on deep pages — `?page=9000`.

    `OFFSET 179980` obriga a base de dados a percorrer e deitar fora 179 980 linhas; e cada
    página paga um `COUNT(*)` da tabela inteira para dizer quantas páginas há.
    `OFFSET 179980` makes the database walk and discard 179,980 rows; and every page pays
    for a `COUNT(*)` over the whole table to report the number of pages.
    """

    queryset = Order.objects.order_by("-id")
    serializer_class = OrderRowSerializer
    permission_classes = [IsGestor]
    schema = None  # fora do OpenAPI: não é API do produto · not part of the product API
    pagination_class = PageNumberPagination
    filter_backends = []


class OrderCursor(CursorPagination):
    ordering = "-id"  # uma coluna única e indexada · a unique, indexed column
    page_size = 20


class OrdersCursorViewSet(OrdersOffsetViewSet):
    """CORRIGIDO · FIXED — `WHERE id < <último visto> ORDER BY id DESC LIMIT 21`.

    Qualquer página custa o mesmo que a primeira. O preço: não há «página 37» nem total;
    só `next` e `previous`. Para um feed, um histórico ou um scroll infinito é o que se quer.
    Any page costs the same as the first. The price: no "page 37" and no total; only
    `next` and `previous`. For a feed, a history or infinite scroll that is what you want.
    """

    pagination_class = OrderCursor
