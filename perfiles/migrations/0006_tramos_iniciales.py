from django.db import migrations


def cargar(apps, schema_editor):
    from perfiles.tramos import crear_iniciales

    TramoPrecio = apps.get_model("perfiles", "TramoPrecio")
    for perfil in apps.get_model("perfiles", "PerfilImpresion").objects.all():
        if not TramoPrecio.objects.filter(perfil_id=perfil.pk).exists():
            crear_iniciales(perfil, TramoPrecio)


class Migration(migrations.Migration):
    dependencies = [("perfiles", "0005_tramos_precio")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
