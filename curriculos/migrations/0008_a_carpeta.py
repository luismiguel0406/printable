"""Los currículums pasan de la base de datos a la carpeta de documentos (Documentos públicos\\Printable)."""

import shutil
from dataclasses import asdict
from pathlib import Path

from django.conf import settings
from django.db import migrations, models


def pasar_a_carpeta(apps, schema_editor):
    from curriculos import almacen

    Curriculum = apps.get_model("curriculos", "Curriculum")
    Transcripcion = apps.get_model("curriculos", "Transcripcion")
    Cobro = apps.get_model("curriculos", "CobroCurriculum")
    Huella = apps.get_model("curriculos", "HuellaDocumento")
    media = Path(settings.MEDIA_ROOT)
    for cv in Curriculum.objects.all():
        codigo = str(cv.pk)  # el número de siempre: los sellos de los PDF viejos siguen valiendo
        nuevo = almacen.Curriculum(pk=codigo, cliente=cv.cliente, telefono=cv.telefono, datos=cv.datos,
                                   plantilla=cv.plantilla, creado=cv.creado, actualizado=cv.actualizado,
                                   usuario=cv.usuario.username if cv.usuario_id else "")
        nuevo.save(tocar=False)
        viejos = []
        if cv.foto and (media / cv.foto.name).exists():
            nuevo.foto_archivo = "foto" + (Path(cv.foto.name).suffix.lower() or ".jpg")
            shutil.copy2(media / cv.foto.name, nuevo.carpeta / nuevo.foto_archivo)
            viejos.append(media / cv.foto.name)
            nuevo.save(tocar=False)
        lista = []
        for t in Transcripcion.objects.filter(curriculum_id=cv.pk).order_by("orden", "pk"):
            archivo = ""
            if t.archivo and (media / t.archivo.name).exists():
                (nuevo.carpeta / "audios").mkdir(exist_ok=True)
                archivo = Path(t.archivo.name).name
                shutil.copy2(media / t.archivo.name, nuevo.carpeta / "audios" / archivo)
                viejos.append(media / t.archivo.name)
            lista.append(almacen.Transcripcion(pk=t.pk, tipo=t.tipo, nombre=t.nombre, archivo=archivo, orden=t.orden,
                                               estado=t.estado, texto=t.texto, error=t.error, creado=t.creado.isoformat()))
        if lista:
            almacen.CURRICULOS.escribir_json(codigo, "audios.json", [asdict(t) for t in lista])
        Cobro.objects.filter(curriculum_id=cv.pk).update(curriculum_codigo=codigo)
        Cobro.objects.filter(curriculum_id=cv.pk, documento="").update(documento=f"Currículum de {cv.cliente}"[:255])
        Huella.objects.filter(curriculum_id=cv.pk).update(curriculum_codigo=codigo)
        for v in viejos:  # ya están en la carpeta: fuera de Printable
            v.unlink(missing_ok=True)


class Migration(migrations.Migration):
    dependencies = [
        ("curriculos", "0007_cobrocurriculum_correo_cobrocurriculum_telefono_and_more"),
        ("documentos", "0001_initial"),
    ]
    operations = [
        migrations.AddField("cobrocurriculum", "curriculum_codigo",
                            models.CharField(blank=True, db_index=True, max_length=12)),
        migrations.AddField("huelladocumento", "curriculum_codigo", models.CharField(blank=True, max_length=12)),
        migrations.RunPython(pasar_a_carpeta, migrations.RunPython.noop),
    ]
