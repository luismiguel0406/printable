from django.db import migrations


def cargar(apps, schema_editor):
    from papeleria.catalogo_inicial import cargar as cargar_productos

    cargar_productos(apps.get_model("papeleria", "Articulo"))


class Migration(migrations.Migration):
    dependencies = [("papeleria", "0001_initial")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
