from django.db import migrations, models


def copiar(apps, schema_editor):
    Trabajo = apps.get_model("trabajos", "Trabajo")
    for t in Trabajo.objects.exclude(curriculum_cv=None).only("pk", "curriculum_cv_id"):
        Trabajo.objects.filter(pk=t.pk).update(curriculum_codigo=str(t.curriculum_cv_id))


class Migration(migrations.Migration):
    dependencies = [("trabajos", "0013_trabajo_carta_cobro_trabajo_carta_estado"), ("curriculos", "0008_a_carpeta")]
    operations = [
        migrations.AddField("trabajo", "curriculum_codigo", models.CharField(blank=True, max_length=12)),
        migrations.RunPython(copiar, migrations.RunPython.noop),
        migrations.RemoveField("trabajo", "curriculum_cv"),
    ]
