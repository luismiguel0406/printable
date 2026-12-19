import functools
import io

import fitz
import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from docx import Document

from curriculos import word
from curriculos.datos import limpiar
from curriculos.models import PlantillaWord

from .test_curriculos import POST

pytestmark = pytest.mark.django_db
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture(autouse=True)
def media(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    # el cobro del servicio se prueba en test_cobro.py; aquí el currículum ya está cobrado
    monkeypatch.setattr("curriculos.views._falta_cobro", lambda request, cv: None)


def docx(*parrafos) -> bytes:
    d = Document()
    for p in parrafos:
        d.add_paragraph(p)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


BUENA = docx("{{ nombre }} — {{ puesto }}", "{{ telefono }} {{ correo }}",
             "{%p for e in experiencia %}", "{{ e.puesto }} en {{ e.empresa }} ({{ e.fechas }})", "{%p endfor %}",
             "{%p for e in estudios %}", "{{ e.titulo }}", "{%p endfor %}", "{{ foto }}")


def test_validar_acepta_marcas_conocidas_y_rechaza_desconocidas(tmp_path):
    (tmp_path / "b.docx").write_bytes(BUENA)
    assert word.validar(tmp_path / "b.docx") == []
    (tmp_path / "m.docx").write_bytes(docx("{{ nombe }}", "{{ telefono }}"))
    assert word.validar(tmp_path / "m.docx") == ["nombe"]


def test_validar_sintaxis_rota(tmp_path):
    (tmp_path / "r.docx").write_bytes(docx("{% for e in experiencia %}{{ e.puesto }}"))
    with pytest.raises(word.ErrorPlantilla):
        word.validar(tmp_path / "r.docx")


def test_llenar_pone_los_datos(tmp_path):
    (tmp_path / "b.docx").write_bytes(BUENA)
    destino = tmp_path / "lleno.docx"
    word.llenar(tmp_path / "b.docx", limpiar(POST), None, destino)
    texto = "\n".join(p.text for p in Document(destino).paragraphs)
    assert "María Fernanda Reyes — Asistente" in texto and "Cajera en La Económica (2020 – 2023)" in texto and "Bachiller" in texto
    assert "{{" not in texto and "{%" not in texto


def subir(cliente, nombre="Azul", contenido=BUENA, archivo="mia.docx"):
    return cliente.post(reverse("curriculos:plantillas"), {"nombre": nombre, "archivo": SimpleUploadedFile(archivo, contenido, DOCX)})


def test_solo_el_dueno_sube_plantillas(cliente_empleado, client):
    assert subir(cliente_empleado).status_code == 403
    assert subir(client).status_code == 302
    assert PlantillaWord.objects.get().nombre == "Azul"


def test_subir_con_marca_mala_muestra_cual(client):
    r = subir(client, contenido=docx("{{ nombe }}"))
    assert r.status_code == 200 and "nombe" in r.content.decode() and not PlantillaWord.objects.exists()


def test_subir_algo_que_no_es_word(client):
    r = subir(client, contenido=b"no es word", archivo="x.docx")
    assert r.status_code == 200 and "Word" in r.content.decode() and not PlantillaWord.objects.exists()


def test_ejemplo_descargable_pasa_la_validacion(client, tmp_path):
    r = client.get(reverse("curriculos:plantilla_ejemplo"))
    assert r["Content-Type"] == DOCX
    (tmp_path / "e.docx").write_bytes(b"".join(r.streaming_content) if r.streaming else r.content)
    assert word.validar(tmp_path / "e.docx") == []


def test_editor_ofrece_las_plantillas_word(client):
    subir(client)
    p = PlantillaWord.objects.get()
    client.post(reverse("curriculos:nuevo"), {**POST, "plantilla": f"word-{p.pk}"})
    cv = unico_cv()
    assert cv.plantilla == f"word-{p.pk}"
    html = client.get(reverse("curriculos:editar", args=[cv.pk])).content.decode()
    assert "7 · Azul" in html


@functools.cache
def puede_convertir_word() -> bool:
    """Prueba una conversión de verdad: tener la librería de Word no significa tener Word instalado."""
    import tempfile
    from pathlib import Path

    from docx import Document

    from trabajos.conversion import ArchivoNoValido, convertir_word_a_pdf
    with tempfile.TemporaryDirectory() as d:
        doc = Path(d) / "prueba.docx"
        Document().save(doc)
        try:
            return convertir_word_a_pdf(doc, Path(d) / "pdf").exists()
        except ArchivoNoValido:
            return False


@pytest.mark.skipif(not puede_convertir_word(), reason="sin Word ni LibreOffice")
def test_enviar_con_plantilla_word_crea_el_trabajo(client):
    from trabajos.models import Trabajo
    subir(client)
    p = PlantillaWord.objects.get()
    client.post(reverse("curriculos:nuevo"), {**POST, "plantilla": f"word-{p.pk}"})
    cv = unico_cv()
    r = client.post(reverse("curriculos:enviar", args=[cv.pk]), {**POST, "plantilla": f"word-{p.pk}"})
    t = Trabajo.objects.get()
    assert r["Location"].endswith(f"?trabajo={t.pk}")
    assert "María Fernanda Reyes" in fitz.open(t.ruta_normalizada)[0].get_text()


@pytest.mark.skipif(not puede_convertir_word(), reason="sin Word ni LibreOffice")
def test_vista_previa_word_es_una_imagen(client):
    subir(client)
    p = PlantillaWord.objects.get()
    r = client.post(reverse("curriculos:vista"), {**POST, "plantilla": f"word-{p.pk}"})
    assert 'src="data:image/png;base64,' in r.content.decode()


def test_descargar_word_lleno(client):
    subir(client)
    p = PlantillaWord.objects.get()
    client.post(reverse("curriculos:nuevo"), {**POST, "plantilla": f"word-{p.pk}"})
    cv = unico_cv()
    r = client.post(reverse("curriculos:descargar_word", args=[cv.pk]), {**POST, "plantilla": f"word-{p.pk}"})
    assert r["Content-Type"] == DOCX
    d = Document(io.BytesIO(b"".join(r.streaming_content)))
    assert "María Fernanda Reyes" in d.paragraphs[0].text


def test_borrar_plantilla_y_cvs_que_la_usaban_vuelven_a_clasica(client):
    subir(client)
    p = PlantillaWord.objects.get()
    client.post(reverse("curriculos:nuevo"), {**POST, "plantilla": f"word-{p.pk}"})
    client.post(reverse("curriculos:plantilla_borrar", args=[p.pk]))
    assert not PlantillaWord.objects.exists() and unico_cv().plantilla == "clasica"


def _docx_con_imagen(tmp_path, descr):
    from docx.shared import Mm
    from PIL import Image
    Image.new("RGB", (100, 100), (0, 0, 255)).save(tmp_path / "azul.png")
    d = Document()
    d.add_paragraph("{{ nombre }}")
    d.add_picture(str(tmp_path / "azul.png"), width=Mm(30))
    d.inline_shapes[0]._inline.docPr.set("descr", descr)
    ruta = tmp_path / f"img-{descr}.docx"
    d.save(ruta)
    return ruta


def _primera_imagen(ruta):
    from PIL import Image
    d = Document(ruta)
    blob = next(p for p in d.part.related_parts.values() if "image" in p.content_type).blob
    return Image.open(io.BytesIO(blob)).convert("RGB")


def test_imagen_con_texto_alternativo_foto_se_cambia_por_la_del_cliente(tmp_path):
    from PIL import Image
    plantilla = _docx_con_imagen(tmp_path, "Foto")
    Image.new("RGB", (300, 400), (255, 0, 0)).save(tmp_path / "cliente.jpg")
    destino = word.llenar(plantilla, limpiar(POST), tmp_path / "cliente.jpg", tmp_path / "lleno.docx")
    r, g, b = _primera_imagen(destino).getpixel((50, 50))
    assert r > 200 and b < 60


def test_sin_foto_del_cliente_la_imagen_queda_neutra(tmp_path):
    plantilla = _docx_con_imagen(tmp_path, "foto")
    destino = word.llenar(plantilla, limpiar(POST), None, tmp_path / "lleno.docx")
    r, g, b = _primera_imagen(destino).getpixel((50, 50))
    assert not (b > 200 and r < 60)  # ya no es la imagen azul de muestra


def test_otras_imagenes_no_se_tocan(tmp_path):
    from PIL import Image
    plantilla = _docx_con_imagen(tmp_path, "logo")
    Image.new("RGB", (300, 400), (255, 0, 0)).save(tmp_path / "cliente.jpg")
    destino = word.llenar(plantilla, limpiar(POST), tmp_path / "cliente.jpg", tmp_path / "lleno.docx")
    r, g, b = _primera_imagen(destino).getpixel((50, 50))
    assert b > 200 and r < 60


@pytest.mark.parametrize("clave", ["word-sencilla", "word-circulo", "word-franja"])
def test_plantillas_de_luis_vienen_precargadas_y_validas(clave):
    from curriculos.views import opciones_plantilla, ruta_word
    assert clave in opciones_plantilla()
    assert word.validar(ruta_word(clave)) == []


def test_plantillas_de_luis_sin_datos_de_ejemplo(tmp_path):
    from curriculos.views import ruta_word
    for clave in ("word-sencilla", "word-circulo", "word-franja"):
        lleno = word.llenar(ruta_word(clave), limpiar(POST), None, tmp_path / f"{clave}.docx")
        texto = " ".join(p.text for p in Document(lleno).paragraphs)
        import zipfile
        xml = zipfile.ZipFile(lleno).read("word/document.xml").decode()
        for resto in ("Marelyn", "Lorem", "Elvira", "[Nombre", "ejemplo.com", "849-889"):
            assert resto not in xml
        assert "María Fernanda Reyes" in xml
