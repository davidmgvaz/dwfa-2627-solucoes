# Aula 09 — Guião para repetir a demonstração · Step-by-step guide (PT)

> **Para que serve:** repetir no vosso computador, ao vosso ritmo, o que foi mostrado na Aula 09: os três problemas de performance medidos antes e depois, e a aplicação observada com métricas e logs. Demora cerca de **45 minutos**.
> **Não se entrega.** É matéria do teste de 14/12 e é o melhor ensaio para a Ficha 06, que se faz no projeto do vosso grupo.
> **Os números** deste guião foram medidos num portátil; os vossos serão diferentes. O que interessa é a proporção entre o «antes» e o «depois».

## O que precisam

- Docker Desktop a correr, com cerca de 2 GB livres.
- Git e Python 3.10 ou mais recente (só para o script de medição; não precisam de instalar nada com `pip`).
- As portas 80, 3000 e 9090 livres. Se a 80 estiver ocupada, usem a 8080 (Passo 1).
- Em Windows, usem o PowerShell ou o Git Bash. Onde este guião escreve `python3`, em Windows pode ser `python` ou `py`.

## Passo 1 — Pôr a aplicação a correr (≈ 5 min)

```sh
git clone https://github.com/davidmgvaz/dwfa-2627-solucoes.git
cd dwfa-2627-solucoes/aula-09
cp env.example .env
```

Abram o `.env` e mudem `SECRET_KEY` e `POSTGRES_PASSWORD` para um valor qualquer. Se a porta 80 estiver ocupada, ponham `HTTP_PORT=8080` e, no resto do guião, troquem `http://localhost` por `http://localhost:8080`.

```sh
docker compose -f compose.prod.yaml -f compose.obs.yaml up --build -d
docker compose -f compose.prod.yaml exec web python manage.py migrate
docker compose -f compose.prod.yaml exec web python manage.py seed --big
```

A primeira construção das imagens demora alguns minutos. O último comando termina com:

```text
seed: 4 categories, 40 products, 3 customers, 30 new orders (30 total)
seed --big: +200000 orders (200030 total)
```

**Corram o `seed --big` uma só vez**: cada execução acrescenta mais 200 000 encomendas.

**Verificação:** `http://localhost` mostra a loja. Utilizadores de demonstração: `ana` (cliente) e `gestora` (gestora), ambas com a palavra-passe `pass1234`.

**Onde está o código:** `shop/management/commands/seed.py`. O bloco `BIG_SQL` cria as 200 000 encomendas e as 400 000 linhas com `generate_series`, numa só instrução SQL.

## Passo 2 — Medir cada pedido (≈ 5 min)

1. Abram `http://localhost`, entrem como `ana` e abram as ferramentas de programador do browser (F12), no painel **Network**. Recarreguem a página.
2. Cliquem no pedido `products/` e abram o separador **Timing**. Em «Server Timing» aparecem duas barras: `app` (duração total no servidor) e `db` (tempo na base de dados, com o número de *queries*).
3. Num terminal, vejam a linha de log que esse pedido escreveu:

```sh
docker compose -f compose.prod.yaml logs web --tail 20
```

Entre as linhas do servidor há uma em JSON por pedido, com os campos `view`, `status`, `duration_ms`, `db_queries`, `db_ms` e `request_id`.

**Onde está o código:** `core/middleware.py` (60 linhas: um contador de *queries* com `connection.execute_wrapper`, um relógio, a linha de log e o cabeçalho `Server-Timing`) e `core/logs.py` (o formatador JSON).

**Perguntas:** porque é que o log tem o `user_id` e não o email? O que vos diz um pedido com `db_ms` muito perto de `duration_ms`? E um com `db_ms` pequeno e `duration_ms` grande?

## Passo 3 — Problema 1: o N+1 e a correção que não corrigiu (≈ 10 min)

O script `scripts/measure.py` faz login, aquece com três pedidos, repete trinta e mostra a mediana, o p95 e o que o servidor disse sobre as *queries*. Recebe o caminho a seguir a `http://localhost/api/v1/` (com outra porta: `--base http://localhost:8080/api/v1`). Os endpoints `/api/v1/lab/…` são só para gestores.

```sh
python3 scripts/measure.py lab/orders-nplus1/ -u gestora -p pass1234
python3 scripts/measure.py lab/orders-groupby/ -u gestora -p pass1234
python3 scripts/measure.py lab/orders-prefetch/ -u gestora -p pass1234
```

Leiam a última linha de cada saída (`servidor · server`). O que se mediu na preparação da aula:

| Endpoint | O que é | *Queries* | Na base de dados |
|---|---|---|---|
| `orders-nplus1` | o serializer vai buscar cliente, linhas e produtos encomenda a encomenda | 124 | ≈ 17–25 ms |
| `orders-groupby` | `select_related` + `prefetch_related`, e o total com `annotate(Sum(...))` | 5 | ≈ 36–75 ms |
| `orders-prefetch` | o mesmo, com o total numa subquery correlacionada | 5 | ≈ 10 ms |

A segunda linha é a lição: **124 *queries* passaram a 5 e a base de dados ficou mais lenta**, porque o `annotate(Sum)` faz `JOIN` e `GROUP BY` sobre as 200 000 encomendas antes de cortar a página de 20.

**Onde está o código:** `shop/lab.py`, linhas 26–99 (os três *viewsets*, um a seguir ao outro) e `order_total_subquery()` em `shop/models.py`.

**Perguntas:** na vista `OrdersNPlusOneViewSet` não há nenhum ciclo; onde nascem as 124 *queries*? Quando se usa `select_related` e quando se usa `prefetch_related`? Porque é que a subquery só é calculada para 20 linhas?

> Se o script responder `login falhou: HTTP 429`, fizeram mais de 10 logins num minuto: é o limite da Ficha 03 a funcionar. Esperem um minuto.

## Passo 4 — Problema 2: ler um plano e criar um índice (≈ 8 min)

A pergunta é «as 20 encomendas pendentes mais recentes». Primeiro sem o índice:

```sh
docker compose -f compose.prod.yaml exec web python manage.py migrate shop 0003
docker compose -f compose.prod.yaml exec web python manage.py lab_explain
```

```text
->  Sort  Sort Key: created_at DESC   Sort Method: top-N heapsort
  ->  Parallel Seq Scan on shop_order
        Filter: ((status)::text = 'pending'::text)
        Rows Removed by Filter: 99000
        Buffers: shared hit=1530
Execution Time: 6.581 ms
```

Depois com o índice, que é a migração `0004`:

```sh
docker compose -f compose.prod.yaml exec web python manage.py migrate
docker compose -f compose.prod.yaml exec web python manage.py lab_explain
```

```text
->  Index Scan using order_status_created_idx on shop_order
      Index Cond: ((status)::text = 'pending'::text)
      Buffers: shared hit=4
Execution Time: 0.083 ms
```

Um plano lê-se de baixo para cima. Procurem três coisas: um `Seq Scan` com muitas linhas removidas pelo filtro, um `Sort` que um índice podia ter evitado, e os `Buffers` (páginas lidas), que são o número mais honesto porque não variam de corrida para corrida.

**Onde está o código:** `shop/migrations/0004_aula09_order_status_created_idx.py`, `recent_orders()` em `shop/lab.py` e o comando `shop/management/commands/lab_explain.py`.

**Perguntas:** o índice é `(status, -created_at)`; serviria esta pergunta se fosse `(-created_at, status)`? Só 1% das encomendas estão pendentes; o ganho seria o mesmo para `status="paid"` (70%)? Quanto custa um índice, e a quem?

## Passo 5 — Problema 3: a página 9 000 (≈ 4 min)

```sh
python3 scripts/measure.py "lab/orders-offset/?page=9000" -u gestora -p pass1234
python3 scripts/measure.py lab/orders-cursor/ -u gestora -p pass1234
```

| Endpoint | SQL | *Queries* | Na base de dados |
|---|---|---|---|
| `orders-offset/?page=9000` | `count(*)` da tabela inteira + `LIMIT 20 OFFSET 179980` | 4 | ≈ 17 ms |
| `orders-cursor` | `WHERE id < … ORDER BY id DESC LIMIT 21` | 3 | ≈ 1 ms |

Experimentem `?page=1` no primeiro: continua a pagar o `count(*)`.

**Onde está o código:** `shop/lab.py`, linhas 134–165.

**Perguntas:** o que se perde com a paginação por cursor? Em que ecrãs da vossa aplicação faz sentido, e em quais não?

## Passo 6 — O teste que guarda a correção (≈ 3 min, só leitura)

Abram `shop/tests/test_aula09_performance.py` e leiam o primeiro teste. Não mede tempo: afirma que a lista de encomendas faz **o mesmo número de *queries* com 5 encomendas e com 20**. É essa a forma do teste que a Ficha 06 pede a cada elemento do grupo.

**Pergunta:** porque é que `assert elapsed < 0.1` seria um mau teste?

## Passo 7 — Observabilidade: métricas, Prometheus e Grafana (≈ 8 min)

1. **Prometheus** — `http://localhost:9090/targets`: o alvo `shop` tem de estar `UP`. É o Prometheus que vai buscar os números a `/metrics`, de 5 em 5 segundos.
2. **Grafana** — `http://localhost:3000`: abre no painel «Shop — pedidos e negócio».
3. Gerem tráfego durante um minuto, em dois terminais:

```sh
python3 scripts/measure.py lab/orders-nplus1/ -u gestora -p pass1234 -n 600 -c 2
python3 scripts/measure.py lab/orders-prefetch/ -u gestora -p pass1234 -n 600 -c 2
```

4. No Grafana, vejam o painel **«Queries por pedido, p95 por vista»**: a linha do `lab-nplus1-list` fica perto dos 140, a do `lab-prefetch-list` junto ao zero. É um N+1 visto de produção, sem ninguém ter andado à procura dele.
5. Na loja, com a `ana`, paguem uma encomenda pendente. No Grafana, «Encomendas pagas» sobe 1 ao fim de alguns segundos.
6. Confirmem que as métricas não são públicas: `http://localhost/metrics` responde `404`. O Prometheus lê-as por dentro da rede dos contentores.

**Onde está o código:** `core/metrics.py` (três métricas nossas), `shop/services.py` (o contador é incrementado no `on_commit`), `compose.obs.yaml`, `obs/prometheus.yml`, `obs/alerts.yml` e `obs/grafana/`.

**Perguntas:** porque é que o contador só conta depois do *commit*? Porque é que a etiqueta é o nome da vista e não o URL? Para que serve o `for: 5m` nos alertas?

## Passo 8 — Desafio: o problema que ficou de propósito (≈ 5 min)

A lista real de encomendas ainda gasta cerca de 50 ms na base de dados para um gestor:

```sh
python3 scripts/measure.py orders/ -u gestora -p pass1234
```

Descubram porquê e corrijam-no. Pistas, por ordem; parem na primeira que chegar:

1. A vista está em `shop/views.py` (`OrderViewSet`). Por que coluna ordena?
2. Há algum índice que comece por essa coluna? Vejam `Meta.indexes` do `Order` em `shop/models.py`.
3. Para experimentar sem reconstruir a imagem, criem o índice diretamente na base de dados e meçam outra vez:

```sh
docker compose -f compose.prod.yaml exec db psql -U dwfa -d dwfa
```

```sql
CREATE INDEX order_created_idx ON shop_order (created_at DESC);
\q
```

Na preparação da aula, a base de dados passou de ≈ 50 ms para ≈ 7 ms. Num projeto a sério o índice entra no modelo e numa migração, não à mão; aqui é só para medirem o efeito. Para o tirar, no mesmo `psql`: `DROP INDEX order_created_idx;`

## Passo 9 — Desligar

```sh
docker compose -f compose.prod.yaml -f compose.obs.yaml down -v
```

O `-v` apaga também os dados (as 200 000 encomendas ocupam espaço). Sem `-v` ficam para a próxima vez.

## Se alguma coisa não funcionar

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| `required variable SECRET_KEY is missing` | não há `.env` | `cp env.example .env` e editar |
| `port is already allocated` | porta 80, 3000 ou 9090 ocupada | no `.env`: `HTTP_PORT=8080`, `GRAFANA_PORT=3001` ou `PROMETHEUS_PORT=9091` |
| `400 Bad Request` em tudo | `ALLOWED_HOSTS` sem `localhost` | repor `ALLOWED_HOSTS=localhost` no `.env` |
| redirecionamento infinito para `https://` | falta `HTTPS=false` no `.env` | repor a linha e `up -d` outra vez |
| `502` depois de um `up --build` | o Nginx ficou com o endereço antigo da API | `docker compose -f compose.prod.yaml restart nginx` |
| `login falhou: HTTP 429` | mais de 10 logins num minuto | esperar um minuto |
| `HTTP [403]` no script | utilizador sem papel de gestor | usar `-u gestora` |
| Grafana sem linhas | não houve tráfego no último minuto | repetir o ponto 3 do Passo 7 e esperar 30 s |
| `lab_explain` mostra logo `Index Scan` | a migração `0004` está aplicada | `migrate shop 0003` primeiro |
| `python3: command not found` (Windows) | o Python chama-se `python` ou `py` | trocar o nome no comando |

## Da demonstração para a Ficha 06

O que fizeram aqui sobre a loja é o que a Ficha 06 pede sobre o **vosso** projeto: copiar `core/middleware.py`, `core/logs.py` e `scripts/measure.py`, criar dados em volume, medir os endpoints do vosso fluxo de negócio, corrigir um por elemento e protegê-lo com um teste. O enunciado está na secção da Aula 09 do Moodle; a entrega é até sexta 04/12/2026, 23h59.
