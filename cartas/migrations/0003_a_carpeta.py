"""Las cartas y las empresas pasan de la base de datos a la carpeta de documentos."""

from django.db import migrations, models


def pasar_a_carpeta(apps, schema_editor):
    from cartas import almacen

    Carta = apps.get_model("cartas", "Carta")
    Empresa = apps.get_model("cartas", "Empresa")
    Cobro = apps.get_model("cartas", "CobroCarta")
    Huella = apps.get_model("cartas", "HuellaCarta")
    for c in Carta.objects.all():
        codigo = str(c.pk)  # el número de siempre: los sellos de los PDF viejos siguen valiendo
        nueva = almacen.Carta(pk=codigo, tipo=c.tipo, persona=c.persona, empresa=c.empresa, datos=c.datos,
                              plantilla=c.plantilla, creado=c.creado, actualizado=c.actualizado,
                              usuario=c.usuario.username if c.usuario_id else "")
        nueva.save(tocar=False)
        Cobro.objects.filter(carta_id=c.pk).update(carta_codigo=codigo, tipo=c.tipo,
                                                   documento=(c.persona or "Sin nombre")[:255])
        Huella.objects.filter(carta_id=c.pk).update(carta_codigo=codigo)
    for e in Empresa.objects.all():
        almacen.recordar_empresa(e.nombre, e.firmante, e.cargo_firmante, e.ciudad)


class Migration(migrations.Migration):
    dependencies = [("cartas", "0002_cobrocarta_documento_alter_cobrocarta_carta_and_more"), ("documentos", "0001_initial")]
    operations = [
        migrations.AddField("cobrocarta", "carta_codigo", models.CharField(blank=True, db_index=True, max_length=12)),
        migrations.AddField("cobrocarta", "tipo", models.CharField(blank=True, max_length=20)),
        migrations.AddField("huellacarta", "carta_codigo", models.CharField(blank=True, max_length=12)),
        migrations.RunPython(pasar_a_carpeta, migrations.RunPython.noop),
    ]
