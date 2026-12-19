import shutil
from pathlib import Path

import fitz
import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.urls import reverse

from curriculos import datos as D
from curriculos import pdf

from curriculos.plantillas import PLANTILLAS, render

pytestmark = pytest.mark.django_db

POST = {
    "nombre": " María Fernanda Reyes ", "puesto": "Asistente", "telefono": "809-555-0142", "correo": "m@c.com",
    "direccion": "Los Mina", "nacimiento": "12/03/1998", "perfil": "Organizada.",
    "exp-0-puesto": "Cajera", "exp-0-empresa": "La Económica", "exp-0-fechas": "2020 – 2023",
    "exp-0-logros": "Cuadre diario\n\n  Entrené cajeras  ",
    "exp-1-puesto": "", "exp-1-empresa": "", "exp-1-fechas": "", "exp-1-logros": "",
    "exp-5-puesto": "Asistente administrativa", "exp-5-empresa": "Ferretería", "exp-5-fechas": "2023 – actual", "exp-5-logros": "",
    "est-0-titulo": "Bachiller", "est-0-institucion": "Liceo", "est-0-fechas": "2016",
    "habilidades": "Excel, Word\nCaja", "idi-0-idioma": "Español", "idi-0-nivel": "Nativo",
    "ref-0-nombre": "", "ref-0-empresa": "", "ref-0-telefono": "",
}


@pytest.fixture(autouse=True)
def media(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    # el cobro del servicio se prueba en test_cobro.py; aquí el currículum ya está cobrado
    monkeypatch.setattr("curriculos.views._falta_cobro", lambda request, cv: None)


# --- Task 1 -------------------------------------------------------------------
def test_limpiar_ordena_filas_y_descarta_vacias():
    d = D.limpiar(POST)
    assert d["nombre"] == "María Fernanda Reyes"
    assert [e["puesto"] for e in d["experiencia"]] == ["Cajera", "Asistente administrativa"]
    assert d["experiencia"][0]["logros"] == ["Cuadre diario", "Entrené cajeras"]
    assert d["habilidades"] == ["Excel", "Word", "Caja"]
    assert d["idiomas"] == [{"idioma": "Español", "nivel": "Nativo"}] and d["referencias"] == []


def test_limpiar_corta_textos_largos():
    d = D.limpiar({"nombre": "x" * 500, "perfil": "y" * 5000})
    assert len(d["nombre"]) == 80 and len(d["perfil"]) == 900


@pytest.mark.parametrize("plantilla", list(PLANTILLAS))
def test_cada_plantilla_muestra_los_datos_y_omite_secciones_vacias(plantilla):
    html = render(D.limpiar(POST), plantilla)
    assert "María Fernanda Reyes" in html and "Cajera" in html and "Entrené cajeras" in html and "Bachiller" in html
    assert "Referencias" not in html


@pytest.mark.parametrize("plantilla", list(PLANTILLAS))
def test_plantillas_escapan_html(plantilla):
    html = render(D.limpiar({"nombre": "<script>alert(1)</script>", "perfil": "<b>x</b>"}), plantilla)
    assert "<script>alert" not in html and "&lt;script&gt;" in html


def test_iniciales_sin_foto_y_clasica_sin_foto():
    d = D.limpiar(POST)
    assert ">MF<" in render(d, "moderna") and ">MF<" in render(d, "destacada")
    assert 'src="/media/f.jpg"' in render(d, "moderna", foto_url="/media/f.jpg")
    assert "/media/f.jpg" not in render(d, "clasica", foto_url="/media/f.jpg")


# --- Task 2 -------------------------------------------------------------------
def test_crear_editar_y_buscar(cliente_empleado):
    r = cliente_empleado.post(reverse("curriculos:nuevo"), {**POST, "plantilla": "moderna"})
    cv = unico_cv()
    assert r.status_code == 302 and r["Location"] == reverse("curriculos:editar", args=[cv.pk])
    assert cv.cliente == "María Fernanda Reyes" and cv.telefono == "809-555-0142" and cv.plantilla == "moderna"
    cliente_empleado.post(reverse("curriculos:editar", args=[cv.pk]), {**POST, "puesto": "Contable", "plantilla": "destacada"})
    cv.refresh_from_db()
    assert cv.datos["puesto"] == "Contable" and cv.plantilla == "destacada"
    html = cliente_empleado.get(reverse("curriculos:lista"), {"q": "0142"}).content.decode()
    assert "María Fernanda Reyes" in html
    assert "María" not in cliente_empleado.get(reverse("curriculos:lista"), {"q": "zzz"}).content.decode().split("<main")[-1]


def test_editor_muestra_formulario_y_botones_de_plantilla(cliente_empleado):
    cliente_empleado.post(reverse("curriculos:nuevo"), POST)
    cv = unico_cv()
    html = cliente_empleado.get(reverse("curriculos:editar", args=[cv.pk])).content.decode()
    assert 'name="exp-0-puesto"' in html and 'value="Cajera"' in html
    for nombre in ("Clásica", "Moderna", "Destacada"):
        assert nombre in html
    assert 'id="vista-previa"' in html


def test_vista_previa_post_devuelve_la_hoja(cliente_empleado):
    r = cliente_empleado.post(reverse("curriculos:vista"), {**POST, "plantilla": "clasica"})
    assert r.status_code == 200 and "María Fernanda Reyes" in r.content.decode()
    assert r["Content-Type"].startswith("text/html")


def test_plantilla_desconocida_usa_clasica(cliente_empleado):
    cliente_empleado.post(reverse("curriculos:nuevo"), {**POST, "plantilla": "rara"})
    assert unico_cv().plantilla == "clasica"


def test_foto_se_guarda_y_una_no_imagen_se_rechaza(cliente_empleado, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image
    import io
    b = io.BytesIO(); Image.new("RGB", (40, 40), "red").save(b, "JPEG")
    cliente_empleado.post(reverse("curriculos:nuevo"), {**POST, "foto": SimpleUploadedFile("f.jpg", b.getvalue(), "image/jpeg")})
    cv = unico_cv()
    assert cv.foto and Path(cv.foto.path).exists()
    r = cliente_empleado.post(reverse("curriculos:editar", args=[cv.pk]), {**POST, "foto": SimpleUploadedFile("x.jpg", b"no", "image/jpeg")})
    assert r.status_code == 200 and "foto" in r.content.decode().lower()


def test_menu_tiene_curriculums(cliente_empleado):
    assert 'href="/documentos/" aria-current="page"' in cliente_empleado.get(reverse("curriculos:lista")).content.decode()


# --- Task 3 -------------------------------------------------------------------
def pdf_falso(paginas=1):
    def hacer(html, destino):
        doc = fitz.open()
        for _ in range(paginas):
            doc.new_page(width=612, height=792).insert_text((72, 72), "CV")
        doc.save(destino)
        return paginas
    return hacer


def test_enviar_a_imprimir_crea_el_trabajo(cliente_empleado, monkeypatch):
    from trabajos.models import Trabajo
    monkeypatch.setattr(pdf, "html_a_pdf", pdf_falso())
    cliente_empleado.post(reverse("curriculos:nuevo"), POST)
    cv = unico_cv()
    r = cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), {**POST, "plantilla": "moderna"})
    t = Trabajo.objects.get()
    assert r["Location"] == f"{reverse('trabajos:imprimir')}?trabajo={t.pk}"
    assert t.nombre_original == "Currículum María Fernanda Reyes.pdf" and t.total_paginas == 1


def test_mas_de_una_hoja_avisa(cliente_empleado, monkeypatch):
    monkeypatch.setattr(pdf, "html_a_pdf", pdf_falso(2))
    cliente_empleado.post(reverse("curriculos:nuevo"), POST)
    r = cliente_empleado.post(reverse("curriculos:enviar", args=[unico_cv().pk]), POST, follow=True)
    assert "2 hojas" in r.content.decode()


def test_descargar_pdf(cliente_empleado, monkeypatch):
    monkeypatch.setattr(pdf, "html_a_pdf", pdf_falso())
    cliente_empleado.post(reverse("curriculos:nuevo"), POST)
    r = cliente_empleado.post(reverse("curriculos:descargar", args=[unico_cv().pk]), POST)
    assert r["Content-Type"] == "application/pdf" and b"".join(r.streaming_content).startswith(b"%PDF")
    assert "Curr" in r["Content-Disposition"]


def test_sin_navegador_avisa_y_guarda(cliente_empleado, monkeypatch):
    def falla(html, destino):
        raise pdf.ErrorPDF("No encontré Edge ni Chrome para crear el PDF.")
    monkeypatch.setattr(pdf, "html_a_pdf", falla)
    cliente_empleado.post(reverse("curriculos:nuevo"), POST)
    cv = unico_cv()
    r = cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), {**POST, "puesto": "Nuevo"}, follow=True)
    assert "No encontré Edge ni Chrome" in r.content.decode()
    cv.refresh_from_db()
    assert cv.datos["puesto"] == "Nuevo"


@pytest.mark.skipif(not pdf.buscar_navegador(), reason="sin Edge/Chrome")
@pytest.mark.parametrize("plantilla", list(PLANTILLAS))
def test_pdf_real_una_hoja_carta(tmp_path, plantilla):
    destino = tmp_path / "cv.pdf"
    n = pdf.html_a_pdf(render(D.limpiar(POST), plantilla, para_pdf=True), destino)
    doc = fitz.open(destino)
    assert n == 1 and doc.page_count == 1
    assert (round(doc[0].rect.width), round(doc[0].rect.height)) == (612, 792)
    assert "María Fernanda Reyes" in doc[0].get_text()


def test_editor_rellena_logros_y_habilidades_sin_restos_de_plantilla(cliente_empleado):
    cliente_empleado.post(reverse("curriculos:nuevo"), POST)
    cv = unico_cv()
    html = cliente_empleado.get(reverse("curriculos:editar", args=[cv.pk])).content.decode()
    assert "{{" not in html and "{%" not in html and "logros|join" not in html
    assert ">Cuadre diario\nEntrené cajeras</textarea>" in html
    assert 'name="habilidades" id="f-hab" value="Excel,Word,Caja"' in html
    # guardar sin tocar nada no inventa experiencias nuevas
    datos = {k: v for k, v in POST.items()}
    cliente_empleado.post(reverse("curriculos:editar", args=[cv.pk]), datos)
    cv.refresh_from_db()
    assert len(cv.datos["experiencia"]) == 2


def test_botones_para_agregar_mas_entradas_con_su_limite(cliente_empleado):
    html = cliente_empleado.get(reverse("curriculos:nuevo")).content.decode()
    for texto in ("+ Agregar otro trabajo", "+ Agregar otro estudio", "+ Agregar otro idioma", "+ Agregar otra referencia"):
        assert texto in html
    assert html.count('data-max="8"') == 4


def test_hasta_8_entradas_por_seccion():
    post = {**{f"exp-{i}-puesto": f"T{i}" for i in range(12)}, "nombre": "X"}
    assert len(D.limpiar(post)["experiencia"]) == 8


def test_lista_sin_columnas_de_telefono_ni_puesto(cliente_empleado):
    from curriculos import almacen
    almacen.crear(cliente="Ana Pérez", telefono="809-555-0101", datos={"nombre": "Ana Pérez", "puesto": "Cajera"})
    html = cliente_empleado.get(reverse("curriculos:lista")).content.decode()
    tabla = html[html.index("<table"):html.index("</table>")]
    assert "Ana Pérez" in tabla and "<th>Teléfono</th>" not in tabla and "<th>Puesto</th>" not in tabla
    assert "809-555-0101" not in tabla and "Cajera" not in tabla
    assert "Ana Pérez" in cliente_empleado.get(reverse("curriculos:lista"), {"q": "809-555"}).content.decode()  # se sigue buscando por teléfono
