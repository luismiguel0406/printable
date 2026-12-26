"""La migración pasa a la carpeta lo que ya estaba en la base de datos (corre una sola vez al actualizar)."""
from decimal import Decimal

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

ANTES = [("curriculos", "0007_cobrocurriculum_correo_cobrocurriculum_telefono_and_more"),
         ("cartas", "0002_cobrocarta_documento_alter_cobrocarta_carta_and_more"),
         ("trabajos", "0013_trabajo_carta_cobro_trabajo_carta_estado"), ("documentos", "0001_initial")]
DESPUES = [("curriculos", "0009_sin_modelos"), ("cartas", "0004_sin_modelos"), ("trabajos", "0014_curriculum_codigo")]


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_pasa_curriculums_cartas_fotos_y_audios_a_la_carpeta(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    (tmp_path / "media" / "curriculos" / "fotos").mkdir(parents=True)
    (tmp_path / "media" / "curriculos" / "audios").mkdir(parents=True)
    (tmp_path / "media" / "curriculos" / "fotos" / "ana.jpg").write_bytes(b"foto")
    (tmp_path / "media" / "curriculos" / "audios" / "x_nota.opus").write_bytes(b"audio")

    ejecutor = MigrationExecutor(connection)
    ejecutor.migrate(ANTES)
    viejas = ejecutor.loader.project_state(ANTES).apps
    cv = viejas.get_model("curriculos", "Curriculum").objects.create(
        cliente="Ana Pérez", telefono="809-555-0101", datos={"nombre": "Ana Pérez"}, plantilla="moderna",
        foto="curriculos/fotos/ana.jpg")
    viejas.get_model("curriculos", "Transcripcion").objects.create(
        curriculum=cv, nombre="nota.opus", archivo="curriculos/audios/x_nota.opus", estado="listo", texto="hola")
    cobro = viejas.get_model("curriculos", "CobroCurriculum").objects.create(curriculum=cv, tipo="hacer", total=Decimal("300"))
    viejas.get_model("trabajos", "Trabajo").objects.create(nombre_original="a.pdf", curriculum_cv=cv)
    carta = viejas.get_model("cartas", "Carta").objects.create(tipo="trabajo", persona="Pedro", empresa="Comercial", datos={"nombre": "Pedro"})
    viejas.get_model("cartas", "CobroCarta").objects.create(carta=carta, total=Decimal("200"))
    viejas.get_model("cartas", "Empresa").objects.create(nombre="Comercial", firmante="L. Ejemplo")

    ejecutor = MigrationExecutor(connection)
    ejecutor.loader.build_graph()
    ejecutor.migrate(DESPUES)

    from cartas import almacen as almacen_cartas
    from cartas.models import CobroCarta
    from curriculos import almacen
    from curriculos.models import CobroCurriculum
    from trabajos.models import Trabajo
    nuevo = almacen.obtener(str(cv.pk))
    assert (nuevo.cliente, nuevo.plantilla, nuevo.datos) == ("Ana Pérez", "moderna", {"nombre": "Ana Pérez"})
    assert nuevo.foto and (nuevo.carpeta / "foto.jpg").read_bytes() == b"foto"
    [t] = almacen.transcripciones(nuevo.pk)
    assert t.texto == "hola" and t.ruta(nuevo.pk).read_bytes() == b"audio"
    assert not (tmp_path / "media" / "curriculos" / "fotos" / "ana.jpg").exists()
    c = CobroCurriculum.objects.get(pk=cobro.pk)
    assert (c.curriculum_codigo, c.documento) == (str(cv.pk), "Currículum de Ana Pérez")
    assert Trabajo.objects.get().curriculum_codigo == str(cv.pk)
    assert almacen_cartas.obtener(str(carta.pk)).persona == "Pedro"
    assert CobroCarta.objects.get().carta_codigo == str(carta.pk)
    assert almacen_cartas.empresa("comercial")["firmante"] == "L. Ejemplo"
