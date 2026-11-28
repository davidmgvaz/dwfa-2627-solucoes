"""Aula 09 — o índice que serve «as mais recentes num estado» · the index for "latest in a status".

PT: para ver o ANTES na demo: `python manage.py migrate shop 0003` e `lab_explain`;
depois `migrate` e `lab_explain` outra vez.
EN: to see the BEFORE in the demo: `python manage.py migrate shop 0003` then `lab_explain`;
then `migrate` and `lab_explain` again.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("shop", "0003_ficha05_receipt_gin")]

    operations = [
        migrations.AddIndex(
            model_name="order",
            index=models.Index(fields=["status", "-created_at"], name="order_status_created_idx"),
        ),
    ]
