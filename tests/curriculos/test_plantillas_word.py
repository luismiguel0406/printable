import io
import shutil

import fitz
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from docx import Document

from curriculos import word
from curriculos.datos import limpiar
from curriculos.models import Curriculum, PlantillaWord

from .test_curriculos import POST

pytestmark = pytest.mark.django_db
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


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
    cv = Curriculum.objects.get()
    assert cv.plantilla == f"word-{p.pk}"
    html = client.get(reverse("curriculos:editar", args=[cv.pk])).content.decode()
    assert "4 · Azul" in html


@pytest.mark.skipif(not shutil.which("soffice") and not word.hay_word(), reason="sin Word ni LibreOffice")
def test_enviar_con_plantilla_word_crea_el_trabajo(client):
    from trabajos.models import Trabajo
    subir(client)
    p = PlantillaWord.objects.get()
    client.post(reverse("curriculos:nuevo"), {**POST, "plantilla": f"word-{p.pk}"})
    cv = Curriculum.objects.get()
    r = client.post(reverse("curriculos:enviar", args=[cv.pk]), {**POST, "plantilla": f"word-{p.pk}"})
    t = Trabajo.objects.get()
    assert r["Location"].endswith(f"?trabajo={t.pk}")
    assert "María Fernanda Reyes" in fitz.open(t.ruta_normalizada)[0].get_text()


@pytest.mark.skipif(not shutil.which("soffice") and not word.hay_word(), reason="sin Word ni LibreOffice")
def test_vista_previa_word_es_una_imagen(client):
    subir(client)
    p = PlantillaWord.objects.get()
    r = client.post(reverse("curriculos:vista"), {**POST, "plantilla": f"word-{p.pk}"})
    assert 'src="data:image/png;base64,' in r.content.decode()


def test_descargar_word_lleno(client):
    subir(client)
    p = PlantillaWord.objects.get()
    client.post(reverse("curriculos:nuevo"), {**POST, "plantilla": f"word-{p.pk}"})
    cv = Curriculum.objects.get()
    r = client.post(reverse("curriculos:descargar_word", args=[cv.pk]), {**POST, "plantilla": f"word-{p.pk}"})
    assert r["Content-Type"] == DOCX
    d = Document(io.BytesIO(b"".join(r.streaming_content)))
    assert "María Fernanda Reyes" in d.paragraphs[0].text


def test_borrar_plantilla_y_cvs_que_la_usaban_vuelven_a_clasica(client):
    subir(client)
    p = PlantillaWord.objects.get()
    client.post(reverse("curriculos:nuevo"), {**POST, "plantilla": f"word-{p.pk}"})
    client.post(reverse("curriculos:plantilla_borrar", args=[p.pk]))
    assert not PlantillaWord.objects.exists() and Curriculum.objects.get().plantilla == "clasica"
