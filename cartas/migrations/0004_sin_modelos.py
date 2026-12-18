from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("cartas", "0003_a_carpeta")]
    operations = [
        migrations.RemoveField("cobrocarta", "carta"),
        migrations.RemoveField("huellacarta", "carta"),
        migrations.DeleteModel("Carta"),
        migrations.DeleteModel("Empresa"),
    ]
