"""Los controles de consola ya no se venden en Papelería (pedido de Luis, 12/12/2026).

Se borran si nunca se vendieron; si ya tienen ventas se ocultan, para que el historial siga cuadrando.
"""

from django.db import migrations

NOMBRES = ["contro ps5", "control ps5", "control gamecube"]


def quitar(apps, schema_editor):
    Articulo = apps.get_model("papeleria", "Articulo")
    LineaVenta = apps.get_model("papeleria", "LineaVenta")
    for a in Articulo.objects.all():
        if a.nombre.strip().lower() not in NOMBRES:
            continue
        if LineaVenta.objects.filter(articulo_id=a.pk).exists():
            a.activo = False
            a.save(update_fields=["activo"])
        else:
            a.delete()


class Migration(migrations.Migration):
    dependencies = [("papeleria", "0003_orden_sin_mayusculas")]
    operations = [migrations.RunPython(quitar, migrations.RunPython.noop)]
