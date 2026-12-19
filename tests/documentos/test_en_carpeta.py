"""Currículums y cartas en la carpeta de documentos de la PC, no en la base de datos."""
import io
import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.urls import reverse
from PIL import Image

from documentos import carpeta
from tests.almacenes import unica_carta, unico_cv
from tests.cartas.test_views import POST as POST_CARTA
from tests.curriculos.test_curriculos import POST as POST_CV

pytestmark = pytest.mark.django_db


def test_no_quedan_tablas_de_documentos_en_la_base():
    tablas = connection.introspection.table_names()
    for vieja in ("curriculos_curriculum", "curriculos_transcripcion", "cartas_carta", "cartas_empresa"):
        assert vieja not in tablas


def test_curriculum_en_su_carpeta_con_foto(cliente_empleado):
    b = io.BytesIO(); Image.new("RGB", (40, 40), "red").save(b, "JPEG")
    cliente_empleado.post(reverse("curriculos:nuevo"), {**POST_CV, "foto": SimpleUploadedFile("f.jpg", b.getvalue(), "image/jpeg")})
    cv = unico_cv()
    assert cv.carpeta == carpeta.raiz() / "Currículums" / f"María Fernanda Reyes ({cv.pk})"
    guardado = json.loads((cv.carpeta / "datos.json").read_text("utf-8"))
    assert guardado["datos"]["nombre"] == "María Fernanda Reyes" and guardado["usuario"] == "caja"
    assert (cv.carpeta / "foto.jpg").exists()
    r = cliente_empleado.get(cv.foto.url)
    assert r["Content-Type"].startswith("image/")
    r.close()  # el servidor lo cierra al terminar de enviarla; en Windows una foto abierta impide renombrar la carpeta
    cliente_empleado.post(reverse("curriculos:editar", args=[cv.pk]), {**POST_CV, "nombre": "María Fernanda Reyes Gil"})
    cv.refresh_from_db()
    assert cv.carpeta.name == f"María Fernanda Reyes Gil ({cv.pk})" and (cv.carpeta / "foto.jpg").exists()
    assert len(list((carpeta.raiz() / "Currículums").iterdir())) == 1


def test_el_pdf_y_el_word_quedan_en_la_carpeta(cliente_empleado, monkeypatch, tmp_path):
    import fitz

    from curriculos import pdf as cvpdf
    monkeypatch.setattr(cvpdf, "html_a_pdf", lambda html, destino: (fitz.open().new_page() and None) or _pdf(destino))
    from curriculos.models import ConfigCurriculos
    ConfigCurriculos.objects.update_or_create(pk=1, defaults={"precio_hacer": 300, "precio_actualizar": 150})
    cliente_empleado.post(reverse("curriculos:nuevo"), {**POST_CV, "accion": "cobrar"})
    cv = unico_cv()
    cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), POST_CV)
    assert (cv.carpeta / "Currículum - María Fernanda Reyes.pdf").exists()


def _pdf(destino):
    import fitz
    doc = fitz.open(); doc.new_page().insert_text((72, 72), "María Fernanda Reyes")
    destino.parent.mkdir(parents=True, exist_ok=True); doc.save(destino)
    return 1


def test_carta_en_su_carpeta_y_empresas(cliente_empleado):
    from cartas.models import ConfigCartas
    ConfigCartas.objects.update_or_create(pk=1, defaults={"precio": 200})
    cliente_empleado.post(reverse("cartas:nueva"), {**POST_CARTA, "accion": "guardar"})
    c = unica_carta()
    assert c.carpeta == carpeta.raiz() / "Cartas" / f"Carta de trabajo - Rafael Rey Lantigua Jorge ({c.pk})"
    assert json.loads((c.carpeta / "datos.json").read_text("utf-8"))["datos"]["cedula"] == "223-0093740-0"
    empresas = json.loads((carpeta.raiz() / "Cartas" / "empresas.json").read_text("utf-8"))
    assert empresas["g soto inventory"]["firmante"] == "G. Soto"


def test_carpeta_borrada_a_mano_no_rompe_la_lista(cliente_empleado):
    import shutil
    cliente_empleado.post(reverse("curriculos:nuevo"), POST_CV)
    cv = unico_cv()
    shutil.rmtree(cv.carpeta)
    assert cliente_empleado.get(reverse("curriculos:lista")).status_code == 200
    assert cliente_empleado.get(reverse("curriculos:editar", args=[cv.pk])).status_code == 404


def test_cambiar_la_carpeta_solo_el_dueno_y_mueve_los_documentos(client, cliente_empleado, tmp_path):
    cliente_empleado.post(reverse("curriculos:nuevo"), POST_CV)
    assert cliente_empleado.get(reverse("documentos_carpeta")).status_code == 403
    nueva = tmp_path / "Mis documentos"
    r = client.post(reverse("documentos_carpeta"), {"ruta": str(nueva)}, follow=True)
    assert carpeta.raiz() == nueva and "movidos" in r.content.decode()
    cv = unico_cv()
    assert cv.carpeta.parent == nueva / "Currículums"
    r = client.post(reverse("documentos_carpeta"), {"ruta": "relativa/no"}, follow=True)
    assert carpeta.raiz() == nueva and "completa" in r.content.decode()


def test_documentos_muestra_la_carpeta_al_dueno(client, cliente_empleado):
    assert str(carpeta.raiz()) in client.get(reverse("documentos")).content.decode()
    assert str(carpeta.raiz()) not in cliente_empleado.get(reverse("documentos")).content.decode()
