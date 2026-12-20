"""Que todo currículum pase por Printable: detector, sello, revisión del dueño y línea en el correo."""
from decimal import Decimal

import fitz
import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.urls import reverse
from django.utils import timezone

from curriculos import detector, sello
from curriculos.models import CobroCurriculum, ConfigCurriculos
from trabajos.models import Trabajo

pytestmark = pytest.mark.django_db

TEXTO_CV = ["Ana Pérez", "809-555-0101 · ana@correo.com", "Perfil", "Responsable y puntual.", "Experiencia laboral",
            "Cajera — Farmacia Carol (2019 – 2022)", "Educación", "Bachiller — Liceo", "Referencias", "Lic. José Peña: 809-555-0190"]


def pdf(tmp_path, lineas, nombre="doc.pdf", paginas=1):
    doc = fitz.open()
    for _ in range(paginas):
        pg = doc.new_page(width=612, height=792)
        for i, l in enumerate(lineas):
            pg.insert_text((72, 72 + 18 * i), l)
    ruta = tmp_path / nombre
    doc.save(ruta)
    return ruta


@pytest.fixture(autouse=True)
def entorno(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    ConfigCurriculos.objects.update_or_create(pk=1, defaults={"precio_hacer": Decimal("300"), "precio_actualizar": Decimal("150")})


# --- detector -------------------------------------------------------------------------
def test_detecta_un_curriculum_por_sus_secciones(tmp_path):
    assert detector.revisar(pdf(tmp_path, TEXTO_CV)) == "cv"


def test_detecta_por_la_palabra_curriculum(tmp_path):
    assert detector.revisar(pdf(tmp_path, ["CURRÍCULUM VITAE", "Juan Díaz"])) == "cv"
    assert detector.revisar(pdf(tmp_path, ["Hoja de vida", "Juan Díaz"], "b.pdf")) == "cv"


@pytest.mark.parametrize("lineas", [
    ["Factura 00123", "Cliente: Ana", "Total RD$ 500"],
    ["Tarea de ciencias", "Referencias: libro de texto"],          # una sola sección no basta
])
def test_otros_documentos_no(tmp_path, lineas):
    assert detector.revisar(pdf(tmp_path, lineas)) == ""


def test_documentos_largos_no_se_toman_por_curriculum(tmp_path):
    assert detector.revisar(pdf(tmp_path, TEXTO_CV, paginas=20)) == ""


def test_informe_largo_con_secciones_sin_contacto_no_es_cv(tmp_path):
    from tests.documentos.test_importar_anexos import varias
    informe = ["Informe de pasantía", "Objetivo", "Experiencia en el área", "Educación continua", "Referencias bibliográficas"]
    assert detector.revisar(varias(tmp_path / "informe.pdf", [["Portada"], informe, ["Conclusión"], ["Anexo"], ["Fin"]])) == ""


def test_sello_de_printable(tmp_path):
    ruta = pdf(tmp_path, TEXTO_CV)
    sello.sellar(ruta, 42)
    assert detector.revisar(ruta) == "printable"
    assert "Experiencia laboral" in fitz.open(ruta)[0].get_text()  # el documento sigue igual


def test_sello_resiste_perder_los_metadatos(tmp_path):
    ruta = pdf(tmp_path, TEXTO_CV)
    sello.sellar(ruta, 42)
    doc = fitz.open(ruta); doc.set_metadata({}); doc.save(tmp_path / "sin.pdf")
    assert detector.revisar(tmp_path / "sin.pdf") == "printable"


# --- en Imprimir ----------------------------------------------------------------------
def crear(tmp_path, lineas, nombre="cv.pdf"):
    from trabajos.servicios import crear_trabajo_desde
    ruta = pdf(tmp_path, lineas, nombre)
    return crear_trabajo_desde(ruta, nombre, "capturado")


def test_trabajo_que_parece_cv_queda_pendiente_y_no_imprime(tmp_path, cliente_empleado, perfil):
    from tests.trabajos.test_views_imprimir import estimar
    t = crear(tmp_path, TEXTO_CV)
    assert t.curriculum_estado == "pendiente"
    html = estimar(cliente_empleado, t, perfil).content.decode()
    assert "Servicio de currículum" in html and "RD$ 300.00" in html and "Lo trajo hecho" in html
    for pista in ("No salió", "Parece un", "autor", "PC del negocio", "revisar", "detect"):
        assert pista not in html
    t.refresh_from_db()
    r = cliente_empleado.post(reverse("trabajos:confirmar", args=[t.pk]), {"huella": t.huella()}, follow=True)
    t.refresh_from_db()
    assert t.estado == "estimado" and "responde la pregunta" in r.content.decode()


def test_documento_normal_no_pregunta(tmp_path):
    assert crear(tmp_path, ["Factura 0001", "Total 500"]).curriculum_estado == ""


def test_lo_trajo_hecho(tmp_path, cliente_empleado):
    t = crear(tmp_path, TEXTO_CV)
    cliente_empleado.post(reverse("curriculos:decidir", args=[t.pk]), {"opcion": "trajo"})
    t.refresh_from_db()
    assert t.curriculum_estado == "trajo" and t.curriculum_por.username == "caja" and not CobroCurriculum.objects.exists()


def test_cobrar_el_servicio(tmp_path, cliente_empleado):
    t = crear(tmp_path, TEXTO_CV)
    cliente_empleado.post(reverse("curriculos:decidir", args=[t.pk]), {"opcion": "cobrar"})
    t.refresh_from_db()
    c = CobroCurriculum.objects.get()
    assert t.curriculum_estado == "cobrado" and t.curriculum_cobro == c
    assert (c.tipo, c.total, c.curriculum_codigo, c.documento) == ("hacer", Decimal("300"), "", "cv.pdf")


def test_los_de_printable_no_preguntan(tmp_path, cliente_empleado, monkeypatch):
    from curriculos import pdf as cvpdf
    
    from .test_curriculos import POST
    def hacer(html, destino):
        pdf(destino.parent, TEXTO_CV, destino.name)
        return 1
    monkeypatch.setattr(cvpdf, "html_a_pdf", hacer)
    cliente_empleado.post(reverse("curriculos:nuevo"), {**POST, "accion": "cobrar"})
    cv = unico_cv()
    cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), POST)
    t = Trabajo.objects.get()
    assert t.curriculum_estado == "printable"


# --- revisión del dueño y correo ---------------------------------------------------------
def test_historial_muestra_los_traidos_solo_al_dueno(tmp_path, client, cliente_empleado):
    t = crear(tmp_path, TEXTO_CV, "cv_de_juan.pdf")
    cliente_empleado.post(reverse("curriculos:decidir", args=[t.pk]), {"opcion": "trajo"})
    html = client.get(reverse("trabajos:historial")).content.decode()
    assert "Currículums que dijeron «traído hecho»" in html and "cv_de_juan.pdf" in html and "caja" in html
    assert "traído hecho»" not in cliente_empleado.get(reverse("trabajos:historial")).content.decode()
    assert client.get(reverse("curriculos:miniatura_trabajo", args=[t.pk]))["Content-Type"] == "image/png"
    assert cliente_empleado.get(reverse("curriculos:miniatura_trabajo", args=[t.pk])).status_code == 403


def test_linea_en_el_correo(tmp_path, cliente_empleado):
    from cuadre import correo
    a = crear(tmp_path, TEXTO_CV, "a.pdf"); b = crear(tmp_path, ["Pedro Gil", "849-555-0300"] + TEXTO_CV[2:], "b.pdf")
    cliente_empleado.post(reverse("curriculos:decidir", args=[a.pk]), {"opcion": "cobrar"})
    cliente_empleado.post(reverse("curriculos:decidir", args=[b.pk]), {"opcion": "trajo"})
    asunto, texto, html = correo.componer(correo.armar(timezone.localdate()))
    assert "Currículums: 1 cobrado · 1 traído hecho" in texto and "traído hecho" in html


def test_detecta_titulos_con_letras_separadas_y_errores_comunes(tmp_path):
    lineas = ["E D U C A C I Ó N", "Liceo", "EXPERIENCIA", "Cajera", "REFRENCIAS", "Ana: 809"]
    assert detector.revisar(pdf(tmp_path, lineas)) == "cv"


# --- autor del archivo -------------------------------------------------------------------
def docx_con_autor(tmp_path, creador, modificado, nombre="cv.docx"):
    from docx import Document
    d = Document()
    for l in TEXTO_CV:
        d.add_paragraph(l)
    d.core_properties.author = creador
    d.core_properties.last_modified_by = modificado
    ruta = tmp_path / nombre
    d.save(ruta)
    return ruta


def test_lee_autores_de_word_y_pdf(tmp_path):
    from curriculos import autor
    assert autor.autores(docx_con_autor(tmp_path, "Family Cyber", "family cyber")) == ["Family Cyber", "family cyber"]
    ruta = pdf(tmp_path, TEXTO_CV)
    doc = fitz.open(ruta); doc.set_metadata({"author": "Pedro", "producer": "Microsoft Word"}); doc.save(tmp_path / "a.pdf")
    assert autor.autores(tmp_path / "a.pdf") == ["Pedro"]
    doc = fitz.open(ruta); doc.set_metadata({"author": "caja", "producer": "clawPDF 0.9"}); doc.save(tmp_path / "b.pdf")
    assert autor.autores(tmp_path / "b.pdf") == []   # Ctrl+P: el «autor» es solo el usuario que imprimió


def subir_word(cliente, ruta):
    from django.core.files.uploadedfile import SimpleUploadedFile
    return cliente.post(reverse("trabajos:imprimir"), {"archivo": SimpleUploadedFile(ruta.name, ruta.read_bytes())})


@pytest.mark.skipif(not __import__("shutil").which("soffice"), reason="sin LibreOffice")
def test_hecho_en_la_pc_del_negocio_no_se_puede_marcar_traido(tmp_path, cliente_empleado, client, perfil):
    ConfigCurriculos.objects.update(autores_negocio="family cyber")
    subir_word(cliente_empleado, docx_con_autor(tmp_path, "Family Cyber", "Family Cyber"))
    t = Trabajo.objects.get()
    assert t.curriculum_estado == "pendiente" and t.curriculum_del_negocio and t.curriculum_autor == "Family Cyber"
    from tests.trabajos.test_views_imprimir import estimar
    html = estimar(cliente_empleado, t, perfil).content.decode()
    assert 'value="trajo"' not in html
    for pista in ("PC del negocio", "Family Cyber", "autor", "editó"):
        assert pista not in html
    cliente_empleado.post(reverse("curriculos:decidir", args=[t.pk]), {"opcion": "trajo"})
    t.refresh_from_db()
    assert t.curriculum_estado == "pendiente"
    client.post(reverse("curriculos:decidir", args=[t.pk]), {"opcion": "trajo"})   # el dueño sí puede
    t.refresh_from_db()
    assert t.curriculum_estado == "trajo"


@pytest.mark.skipif(not __import__("shutil").which("soffice"), reason="sin LibreOffice")
def test_autor_de_fuera_deja_elegir(tmp_path, cliente_empleado):
    ConfigCurriculos.objects.update(autores_negocio="family cyber")
    subir_word(cliente_empleado, docx_con_autor(tmp_path, "Marta Gómez", "Marta Gómez"))
    t = Trabajo.objects.get()
    assert t.curriculum_estado == "pendiente" and not t.curriculum_del_negocio and t.curriculum_autor == "Marta Gómez"


def test_precios_guarda_los_nombres_de_la_pc(client):
    client.post(reverse("curriculos:precios"), {"precio_hacer": "300", "precio_actualizar": "150", "autores_negocio": " Family Cyber , CAJA,,"})
    assert ConfigCurriculos.objects.get().lista_autores() == ["family cyber", "caja"]



def test_sello_no_dice_printable_en_el_pdf(tmp_path):
    ruta = pdf(tmp_path, TEXTO_CV)
    sello.sellar(ruta, 42)
    doc = fitz.open(ruta)
    todo = (str(doc.metadata) + doc[0].get_text()).lower()
    assert "printable" not in todo and "cv:" not in todo


def test_sello_copiado_a_mano_no_vale(tmp_path):
    # inventar la marca sin la clave del sistema no hace pasar un CV como «de Printable»
    assert detector.revisar(pdf(tmp_path, TEXTO_CV + ["ref-42-0123456789abcdef"])) == "cv"


def test_mensaje_neutral_al_no_poder_marcar_traido(tmp_path, cliente_empleado):
    t = crear(tmp_path, TEXTO_CV)
    Trabajo.objects.filter(pk=t.pk).update(curriculum_del_negocio=True)
    r = cliente_empleado.post(reverse("curriculos:decidir", args=[t.pk]), {"opcion": "trajo"}, follow=True)
    html = r.content.decode()
    assert "no está disponible" in html and "PC del negocio" not in html and "autor" not in html
