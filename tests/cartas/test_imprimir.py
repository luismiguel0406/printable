"""Cartas hechas fuera de Printable (Word + Ctrl+P, memoria): se cobran antes de imprimir."""
from datetime import timedelta
from decimal import Decimal

import fitz
import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.urls import reverse
from django.utils import timezone

from cartas import detector
from cartas.models import CobroCarta, ConfigCartas
from trabajos.models import Trabajo

pytestmark = pytest.mark.django_db

CARTA = ["G SOTO INVENTORY", "Santo Domingo, República Dominicana", "18 de diciembre de 2026", "CARTA DE TRABAJO",
         "A quien pueda interesar:", "Por medio de la presente hacemos constar que el señor Rafael Lantigua,",
         "portador de la cédula de identidad y electoral No. 223-0093740-0, labora en nuestra empresa.", "Atentamente,"]


@pytest.fixture(autouse=True)
def entorno(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    ConfigCartas.objects.update_or_create(pk=1, defaults={"precio": Decimal("200")})


def pdf(tmp_path, lineas, nombre="carta.pdf"):
    doc = fitz.open(); pg = doc.new_page(width=612, height=792)
    for i, l in enumerate(lineas):
        pg.insert_text((72, 72 + 18 * i), l, fontsize=10)
    ruta = tmp_path / nombre
    doc.save(ruta)
    return ruta


def crear(tmp_path, lineas, nombre="carta.pdf"):
    from trabajos.servicios import crear_trabajo_desde
    return crear_trabajo_desde(pdf(tmp_path, lineas, nombre), nombre, "capturado")


@pytest.mark.parametrize("lineas", [
    CARTA,
    ["CARTA DE RECOMENDACIÓN", "Ana Pérez"],
    ["Carta de no objeción", "Ana"],
    ["CARTA DE RENUNCIA", "Distinguidos señores:"],
    ["Solicitud de vacaciones", "Ana"],
    ["PODER", "Yo, Ana Pérez, ... otorgo poder amplio y suficiente al señor José Gil"],
    ["A quien pueda interesar:", "Hacemos constar que la señora Ana, cédula No. 001-1234567-8, trabaja aquí."],
])
def test_detecta_cartas(tmp_path, lineas):
    assert detector.es_carta(pdf(tmp_path, lineas))


@pytest.mark.parametrize("lineas", [
    ["Factura 0001", "Total RD$ 500"],
    ["Por medio de la presente le informo que la reunión es el lunes.", "Atentamente,", "Juan"],
    ["Tarea de historia", "El poder legislativo reside en el Congreso."],
])
def test_otros_documentos_no(tmp_path, lineas):
    assert not detector.es_carta(pdf(tmp_path, lineas))


def test_carta_de_fuera_se_cobra_antes_de_imprimir(tmp_path, cliente_empleado, perfil):
    from tests.trabajos.test_views_imprimir import estimar
    t = crear(tmp_path, CARTA)
    assert t.carta_estado == "pendiente" and t.curriculum_estado == ""
    html = estimar(cliente_empleado, t, perfil).content.decode()
    assert "Servicio de carta" in html and "RD$ 200.00" in html and 'value="solo_imprimir"' not in html
    for pista in ("constar", "interesar", "detect", "Parece", "sello"):
        assert pista not in html
    t.refresh_from_db()
    r = cliente_empleado.post(reverse("trabajos:confirmar", args=[t.pk]), {"huella": t.huella()}, follow=True)
    t.refresh_from_db()
    assert t.estado == "estimado" and "Antes de imprimir" in r.content.decode()
    r = cliente_empleado.post(reverse("cartas:decidir", args=[t.pk]), {"opcion": "cobrar"}, follow=True)
    t.refresh_from_db()
    c = CobroCarta.objects.get()
    assert (t.carta_estado, t.carta_cobro, c.carta_codigo, c.documento, c.total) == ("cobrada", c, "", "carta.pdf", Decimal("200"))
    assert "Carta cobrada: RD$ 200.00" in r.content.decode()


def test_la_misma_carta_ya_pagada_no_se_cobra_otra_vez(tmp_path, cliente_empleado):
    cliente_empleado.post(reverse("cartas:decidir", args=[crear(tmp_path, CARTA, "a.pdf").pk]), {"opcion": "cobrar"})
    CobroCarta.objects.update(fecha=timezone.now() - timedelta(days=20))
    assert crear(tmp_path, CARTA, "b.pdf").carta_estado == "pagada"
    CobroCarta.objects.update(anulada=True)
    assert crear(tmp_path, CARTA, "c.pdf").carta_estado == "pendiente"


def test_al_cobrar_se_vuelve_a_revisar(tmp_path, cliente_empleado):
    a, b = crear(tmp_path, CARTA, "a.pdf"), crear(tmp_path, CARTA, "b.pdf")
    cliente_empleado.post(reverse("cartas:decidir", args=[a.pk]), {"opcion": "cobrar"})
    cliente_empleado.post(reverse("cartas:decidir", args=[b.pk]), {"opcion": "cobrar"})
    b.refresh_from_db()
    assert CobroCarta.objects.count() == 1 and b.carta_estado == "pagada"


def test_solo_el_dueno_puede_imprimir_sin_cobrar(tmp_path, cliente_empleado, client, perfil):
    from tests.trabajos.test_views_imprimir import estimar
    t = crear(tmp_path, CARTA)
    cliente_empleado.post(reverse("cartas:decidir", args=[t.pk]), {"opcion": "solo_imprimir"})
    t.refresh_from_db()
    assert t.carta_estado == "pendiente"
    assert 'value="solo_imprimir"' in estimar(client, t, perfil).content.decode()
    client.post(reverse("cartas:decidir", args=[t.pk]), {"opcion": "solo_imprimir"})
    t.refresh_from_db()
    assert t.carta_estado == "sin_cobro" and not CobroCarta.objects.exists()


def _carta_de_printable(cliente):
    from .test_views import POST
    cliente.post(reverse("cartas:nueva"), {**POST, "accion": "guardar"})
    c = unica_carta()
    cliente.post(reverse("cartas:cobrar", args=[c.pk]), POST)
    return c, POST


def test_la_de_printable_no_se_vuelve_a_cobrar(cliente_empleado, monkeypatch):
    from curriculos import pdf as cvpdf

    def pdf_real(html, destino):
        doc = fitz.open(); pg = doc.new_page(width=612, height=792)
        for i, l in enumerate(CARTA):
            pg.insert_text((72, 72 + 18 * i), l, fontsize=10)
        destino.parent.mkdir(parents=True, exist_ok=True); doc.save(destino)
        return 1
    monkeypatch.setattr(cvpdf, "html_a_pdf", pdf_real)
    c, POST = _carta_de_printable(cliente_empleado)
    cliente_empleado.post(reverse("cartas:enviar", args=[c.pk]), POST)
    t = Trabajo.objects.get()
    assert t.carta_estado == "pagada"
    CobroCarta.objects.update(fecha=timezone.now() - timedelta(days=30))
    from trabajos.servicios import crear_trabajo_desde
    assert crear_trabajo_desde(t.ruta_normalizada, "de la memoria.pdf", "subido").carta_estado == "pagada"


def test_un_curriculum_sigue_su_propio_camino(tmp_path):
    from tests.curriculos.test_control import TEXTO_CV
    t = crear(tmp_path, TEXTO_CV, "cv.pdf")
    assert t.curriculum_estado == "pendiente" and t.carta_estado == ""


def test_historial_muestra_cartas_de_fuera(tmp_path, cliente_empleado, client):
    cliente_empleado.post(reverse("cartas:decidir", args=[crear(tmp_path, CARTA, "carta rafael.pdf").pk]), {"opcion": "cobrar"})
    html = client.get(reverse("trabajos:historial")).content.decode()
    assert "carta rafael.pdf" in html


def test_correo_y_caja(tmp_path, cliente_empleado):
    from trabajos.resumen import resumen_del_dia
    cliente_empleado.post(reverse("cartas:decidir", args=[crear(tmp_path, CARTA).pk]), {"opcion": "cobrar"})
    assert resumen_del_dia().cartas == Decimal("200")
