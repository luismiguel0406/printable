import json

import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.urls import reverse

from curriculos import datos as D


from .test_curriculos import POST

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


# --- Mayúsculas automáticas ---------------------------------------------------------
@pytest.mark.parametrize("entra,sale", [
    ("maría de los ángeles pérez", "María de los Ángeles Pérez"),
    ("FARMACIA CAROL", "FARMACIA CAROL"),           # lo escrito a propósito no se toca
    ("McDonald's", "McDonald's"),
    ("universidad autónoma de santo domingo", "Universidad Autónoma de Santo Domingo"),
    ("ferretería y pintura del este", "Ferretería y Pintura del Este"),
])
def test_nombres_propios(entra, sale):
    assert D.nombre_propio(entra) == sale


def test_limpiar_corrige_nombres_y_primera_letra():
    d = D.limpiar({"nombre": "josé taveras", "perfil": "responsable y puntual.", "exp-0-puesto": "cajero",
                   "exp-0-empresa": "supermercado bravo", "exp-0-logros": "cuadre diario\nEntrené cajeros",
                   "est-0-institucion": "liceo juan pablo duarte", "ref-0-nombre": "ana cruz"})
    assert d["nombre"] == "José Taveras" and d["perfil"] == "Responsable y puntual."
    assert d["experiencia"][0]["puesto"] == "Cajero" and d["experiencia"][0]["empresa"] == "Supermercado Bravo"
    assert d["experiencia"][0]["logros"] == ["Cuadre diario", "Entrené cajeros"]
    assert d["estudios"][0]["institucion"] == "Liceo Juan Pablo Duarte" and d["referencias"][0]["nombre"] == "Ana Cruz"


# --- Guardado automático ------------------------------------------------------------
def test_autoguardar_crea_y_luego_actualiza(cliente_empleado):
    r = cliente_empleado.post(reverse("curriculos:autoguardar"), {**POST, "plantilla": "moderna"})
    datos = json.loads(r.content)
    cv = unico_cv()
    assert datos["pk"] == cv.pk and datos["urls"]["editar"] == reverse("curriculos:editar", args=[cv.pk])
    assert set(datos["urls"]) >= {"editar", "enviar", "descargar", "descargar_word", "audios", "cobrar"}
    r = cliente_empleado.post(reverse("curriculos:autoguardar"), {**POST, "cv": cv.pk, "puesto": "Contable"})
    cv.refresh_from_db()
    assert len(almacen_cv.todos()) == 1 and cv.datos["puesto"] == "Contable"


def test_autoguardar_sin_nombre_no_crea_nada(cliente_empleado):
    r = cliente_empleado.post(reverse("curriculos:autoguardar"), {"nombre": "  ", "puesto": "x"})
    assert json.loads(r.content) == {"pk": None} and not almacen_cv.todos()


def test_autoguardar_no_toca_la_foto(cliente_empleado, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image
    import io
    b = io.BytesIO(); Image.new("RGB", (20, 20)).save(b, "JPEG")
    cliente_empleado.post(reverse("curriculos:nuevo"), {**POST, "foto": SimpleUploadedFile("f.jpg", b.getvalue(), "image/jpeg")})
    cv = unico_cv()
    cliente_empleado.post(reverse("curriculos:autoguardar"), {**POST, "cv": cv.pk, "quitar_foto": "1"})
    cv.refresh_from_db()
    assert cv.foto


# --- Editor ---------------------------------------------------------------------------
def test_editor_trae_las_mejoras(cliente_empleado):
    html = cliente_empleado.get(reverse("curriculos:nuevo")).content.decode()
    assert 'id="indice-secciones"' in html and 'id="medidor-hoja"' in html
    assert 'mover-fila' in html and 'id="chips-habilidades"' in html and 'name="habilidades"' in html
    assert 'list="niveles-idioma"' in html and "Intermedio" in html and "hasta hoy" in html
    assert 'id="recortar-foto"' in html


def test_vista_word_dice_cuantas_hojas(monkeypatch, tmp_path):
    from curriculos import word
    import fitz
    def falso(ruta, carpeta):
        doc = fitz.open(); doc.new_page(); doc.new_page(); destino = carpeta / "x.pdf"; doc.save(destino); return destino
    monkeypatch.setattr(word, "a_pdf", falso)
    from curriculos.views import ruta_word
    html = word.vista_png(ruta_word("word-sencilla"), D.limpiar(POST), None)
    assert 'data-hojas="2"' in html
