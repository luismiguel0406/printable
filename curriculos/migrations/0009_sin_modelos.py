from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("curriculos", "0008_a_carpeta"), ("trabajos", "0014_curriculum_codigo")]
    operations = [
        migrations.RemoveField("cobrocurriculum", "curriculum"),
        migrations.RemoveField("huelladocumento", "curriculum"),
        migrations.DeleteModel("Transcripcion"),
        migrations.DeleteModel("Curriculum"),
    ]
