"""Printable decide si un currículum se hizo o se actualizó; el empleado solo cobra lo que toca."""
from datetime import timedelta
from decimal import Decimal

import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.urls import reverse
from django.utils import timezone

from curriculos import sello
from curriculos.models import CobroCurriculum, ConfigCurriculos
from trabajos.models import Trabajo

from .test_control import TEXTO_CV, crear, pdf

pytestmark = pytest.mark.django_db

OTRO_CV = ["Pedro Gil", "849-555-0300 · pedro@correo.com", "Perfil", "Trabajador.", "Experiencia laboral",
           "Mensajero — Colmado Luz (2020 – 2023)", "Educación", "Bachiller", "Referencias", "Ana Pérez: 809-555-0101"]


@pytest.fixture(autouse=True)
def precios(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    ConfigCurriculos.objects.update_or_create(pk=1, defaults={"precio_hacer": Decimal("300"), "precio_actualizar": Decimal("150")})


def cobrar(cliente, t):
    return cliente.post(reverse("curriculos:decidir", args=[t.pk]), {"opcion": "cobrar"}, follow=True)


def atrasar(dias=10):
    CobroCurriculum.objects.update(fecha=timezone.now() - timedelta(days=dias))


def cambiado(lineas):
    return lineas + ["Curso de Excel — Infotep (2024)"]


def test_documento_nuevo_cobra_hacer(tmp_path, cliente_empleado):
    t = crear(tmp_path, TEXTO_CV)
    assert (t.curriculum_estado, t.curriculum_tipo, t.curriculum_reconocido) == ("pendiente", "hacer", False)
    cobrar(cliente_empleado, t)
    c = CobroCurriculum.objects.get()
    t.refresh_from_db()
    assert (c.tipo, c.total, c.telefono, c.correo) == ("hacer", Decimal("300"), "8095550101", "ana@correo.com")
    assert t.curriculum_estado == "cobrado" and t.curriculum_cobro == c


def test_mismo_documento_ya_pagado_no_se_cobra_otra_vez(tmp_path, cliente_empleado):
    cobrar(cliente_empleado, crear(tmp_path, TEXTO_CV, "a.pdf"))
    atrasar(40)
    assert crear(tmp_path, TEXTO_CV, "b.pdf").curriculum_estado == "printable"


def test_misma_persona_otro_dia_con_cambios_es_actualizar(tmp_path, cliente_empleado, perfil):
    from tests.trabajos.test_views_imprimir import estimar
    cobrar(cliente_empleado, crear(tmp_path, TEXTO_CV, "a.pdf"))
    atrasar()
    t = crear(tmp_path, cambiado(TEXTO_CV), "b.pdf")
    assert (t.curriculum_estado, t.curriculum_tipo, t.curriculum_reconocido) == ("pendiente", "actualizar", True)
    html = estimar(cliente_empleado, t, perfil).content.decode()
    assert "Servicio de currículum" in html and "RD$ 150.00" in html and 'value="trajo"' not in html
    for pista in ("Actualizar", "actualiz", "Hacer currículum", "hizo"):
        assert pista not in html
    r = cobrar(cliente_empleado, t)
    assert "ctualiz" not in r.content.decode()
    assert CobroCurriculum.objects.order_by("-pk").first().tipo == "actualizar"


def test_cambios_del_mismo_dia_ya_estan_pagados(tmp_path, cliente_empleado):
    cobrar(cliente_empleado, crear(tmp_path, TEXTO_CV, "a.pdf"))
    assert crear(tmp_path, cambiado(TEXTO_CV), "b.pdf").curriculum_estado == "printable"


def test_por_el_correo_aunque_cambie_el_telefono(tmp_path, cliente_empleado):
    cobrar(cliente_empleado, crear(tmp_path, TEXTO_CV, "a.pdf"))
    atrasar()
    lineas = ["Ana Pérez", "829-555-7777 · ana@correo.com"] + TEXTO_CV[2:]
    assert crear(tmp_path, lineas, "b.pdf").curriculum_tipo == "actualizar"


def test_el_telefono_de_una_referencia_no_cuenta(tmp_path, cliente_empleado):
    cobrar(cliente_empleado, crear(tmp_path, TEXTO_CV, "a.pdf"))   # Ana pagó
    atrasar()
    t = crear(tmp_path, OTRO_CV, "pedro.pdf")                      # Pedro pone a Ana de referencia
    assert (t.curriculum_tipo, t.curriculum_reconocido) == ("hacer", False)


def test_un_cobro_anulado_no_cuenta(tmp_path, cliente_empleado):
    cobrar(cliente_empleado, crear(tmp_path, TEXTO_CV, "a.pdf"))
    CobroCurriculum.objects.update(anulada=True)
    t = crear(tmp_path, TEXTO_CV, "b.pdf")
    assert (t.curriculum_estado, t.curriculum_tipo) == ("pendiente", "hacer")


def _cv_de_ana(dias=10):
    cv = almacen_cv.crear(cliente="Ana", datos={"nombre": "Ana Pérez", "telefono": "809-555-0101", "correo": ""})
    c = CobroCurriculum.objects.create(curriculum_codigo=cv.pk, tipo="hacer", total=300)
    CobroCurriculum.objects.filter(pk=c.pk).update(fecha=timezone.now() - timedelta(days=dias))
    return cv


def test_referencia_y_datos_de_la_misma_persona(tmp_path, cliente_empleado):
    cv = _cv_de_ana()
    ruta = pdf(tmp_path, cambiado(TEXTO_CV), "editado.pdf")
    sello.sellar(ruta, cv.pk)
    from trabajos.servicios import crear_trabajo_desde
    t = crear_trabajo_desde(ruta, "editado.pdf", "subido")
    assert (t.curriculum_estado, t.curriculum_tipo, t.curriculum_codigo) == ("pendiente", "actualizar", cv.pk)
    cobrar(cliente_empleado, t)
    assert CobroCurriculum.objects.order_by("-pk").first().curriculum_codigo == cv.pk


def test_referencia_con_datos_de_otra_persona_es_hacer(tmp_path, cliente_empleado, perfil):
    from tests.trabajos.test_views_imprimir import estimar
    cv = _cv_de_ana()
    ruta = pdf(tmp_path, OTRO_CV[:-1], "pedro.pdf")
    sello.sellar(ruta, cv.pk)
    from trabajos.servicios import crear_trabajo_desde
    t = crear_trabajo_desde(ruta, "pedro.pdf", "subido")
    assert (t.curriculum_estado, t.curriculum_tipo, t.curriculum_reconocido) == ("pendiente", "hacer", True)
    assert 'value="trajo"' not in estimar(cliente_empleado, t, perfil).content.decode()


def test_por_el_nombre_de_un_curriculum_de_printable(tmp_path):
    _cv_de_ana()
    t = crear(tmp_path, ["Ana Pérez", "Perfil", "Experiencia laboral", "Educación", "Referencias"])
    assert t.curriculum_tipo == "actualizar"


def test_curriculum_de_printable_nunca_cobrado_es_hacer_y_reconocido(tmp_path):
    almacen_cv.crear(cliente="Ana", datos={"nombre": "Ana Pérez", "telefono": "809-555-0101"})
    t = crear(tmp_path, TEXTO_CV)
    assert (t.curriculum_tipo, t.curriculum_reconocido) == ("hacer", True)


def test_al_cobrar_se_vuelve_a_revisar(tmp_path, cliente_empleado):
    a, b = crear(tmp_path, TEXTO_CV, "a.pdf"), crear(tmp_path, TEXTO_CV, "b.pdf")   # dos copias en cola
    cobrar(cliente_empleado, a)
    r = cobrar(cliente_empleado, b)
    b.refresh_from_db()
    assert CobroCurriculum.objects.count() == 1 and b.curriculum_estado == "printable"
    assert "ya está pagado" in r.content.decode()


def test_traido_no_vale_si_ya_se_reconoce(tmp_path, cliente_empleado):
    a, b = crear(tmp_path, TEXTO_CV, "a.pdf"), crear(tmp_path, cambiado(TEXTO_CV), "b.pdf")
    cobrar(cliente_empleado, a)
    atrasar()
    cliente_empleado.post(reverse("curriculos:decidir", args=[b.pk]), {"opcion": "trajo"})
    b.refresh_from_db()
    assert b.curriculum_estado == "pendiente"


def test_pdf_de_printable_de_otro_dia_sin_cambios_no_cobra(tmp_path, cliente_empleado, monkeypatch):
    from curriculos import pdf as cvpdf
    from .test_curriculos import POST
    monkeypatch.setattr(cvpdf, "html_a_pdf", lambda html, destino: (pdf(destino.parent, TEXTO_CV, destino.name), 1)[1])
    cliente_empleado.post(reverse("curriculos:nuevo"), {**POST, "accion": "cobrar"})
    cv = unico_cv()
    cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), POST)
    atrasar(30)
    from trabajos.servicios import crear_trabajo_desde
    primero = Trabajo.objects.get()
    otra_vez = crear_trabajo_desde(primero.ruta_normalizada, "de la memoria.pdf", "subido")
    assert otra_vez.curriculum_estado == "printable"


def test_el_word_descargado_lleva_la_referencia(tmp_path):
    from curriculos import word
    from curriculos.views import ruta_word
    destino = word.llenar(ruta_word("word-sencilla"), {**__import__("curriculos.datos", fromlist=["vacio"]).vacio(), "nombre": "Ana Pérez"}, None, tmp_path / "a.docx", ref=sello.ficha(7))
    assert sello.leer_archivo(destino) == "7"
    assert sello.leer_archivo(pdf(tmp_path, TEXTO_CV)) is None


def test_el_empleado_no_ve_el_tipo_en_curriculums(client, cliente_empleado):
    cv = almacen_cv.crear(cliente="Ana", datos={"nombre": "Ana Pérez"})
    for url in (reverse("curriculos:lista"), reverse("curriculos:editar", args=[cv.pk])):
        html = cliente_empleado.get(url).content.decode()
        assert "Hacer currículum" not in html and "Servicio de currículum" in html
    assert "Hacer currículum" in client.get(reverse("curriculos:lista")).content.decode()


@pytest.mark.skipif(not __import__("shutil").which("soffice"), reason="sin LibreOffice")
def test_word_de_printable_editado_otro_dia_es_actualizar(tmp_path, cliente_empleado):
    from curriculos import word
    from curriculos.datos import vacio
    from curriculos.views import ruta_word
    from trabajos.servicios import crear_trabajo_desde
    cv = _cv_de_ana()
    datos = {**vacio(), "nombre": "Ana Pérez", "telefono": "809-555-0101", "perfil": "Cambió el perfil en su casa."}
    destino = tmp_path / "trabajos" / "ana.docx"
    word.llenar(ruta_word("word-sencilla"), datos, None, destino, ref=sello.ficha(cv.pk))
    t = crear_trabajo_desde(destino, "ana.docx", "subido")
    assert (t.curriculum_estado, t.curriculum_tipo, t.curriculum_codigo) == ("pendiente", "actualizar", cv.pk)
