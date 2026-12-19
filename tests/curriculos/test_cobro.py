"""El servicio de currículum se cobra siempre: «Hacer» la primera vez y «Actualizar» cuando cambia otro día."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.urls import reverse
from django.utils import timezone

from curriculos import pdf
from curriculos.models import CobroCurriculum, ConfigCurriculos

from .test_curriculos import POST, pdf_falso

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def entorno(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(pdf, "html_a_pdf", pdf_falso())
    ConfigCurriculos.objects.update_or_create(pk=1, defaults={"precio_hacer": Decimal("300"), "precio_actualizar": Decimal("150")})


@pytest.fixture
def cv(cliente_empleado):
    cliente_empleado.post(reverse("curriculos:nuevo"), POST)
    return unico_cv()


def test_sin_cobrar_no_se_imprime_ni_descarga(cliente_empleado, cv):
    from trabajos.models import Trabajo
    r = cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), POST, follow=True)
    assert "Cobra el servicio" in r.content.decode() and not Trabajo.objects.exists()
    r = cliente_empleado.post(reverse("curriculos:descargar", args=[cv.pk]), POST, follow=True)
    assert r["Content-Type"].startswith("text/html") and "Cobra el servicio" in r.content.decode()


def test_cobrar_hacer_y_luego_imprimir(cliente_empleado, cv):
    from trabajos.models import Trabajo
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST)
    c = CobroCurriculum.objects.get()
    assert (c.tipo, c.total, c.usuario.username) == ("hacer", Decimal("300"), "caja")
    r = cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), POST)
    assert r.status_code == 302 and Trabajo.objects.exists()


def test_cambios_el_mismo_dia_estan_incluidos(cliente_empleado, cv):
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST)
    r = cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), {**POST, "puesto": "Otro puesto"})
    assert r.status_code == 302 and "?trabajo=" in r["Location"]


def ayer(cv):
    CobroCurriculum.objects.update(fecha=timezone.now() - timedelta(days=1))


def test_otro_dia_sin_cambios_no_cobra_de_nuevo(cliente_empleado, cv):
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST)
    ayer(cv)
    r = cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), POST)
    assert "?trabajo=" in r["Location"]


def test_otro_dia_con_cambios_pide_actualizar(cliente_empleado, cv):
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST)
    ayer(cv)
    cambio = {**POST, "puesto": "Contable"}
    r = cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), cambio, follow=True)
    html = r.content.decode()
    assert "RD$ 150.00" in html and "Actualizar currículum" not in html  # el empleado no ve el tipo
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), cambio)
    ultimo = CobroCurriculum.objects.order_by("-pk").first()
    assert (ultimo.tipo, ultimo.total) == ("actualizar", Decimal("150"))
    assert "?trabajo=" in cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), cambio)["Location"]


def test_no_cobra_dos_veces_si_ya_esta_al_dia(cliente_empleado, cv):
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST)
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST)
    assert CobroCurriculum.objects.count() == 1


def test_sin_precios_avisa(cliente_empleado, cv):
    ConfigCurriculos.objects.update(precio_hacer=0)
    r = cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST, follow=True)
    assert "precio" in r.content.decode().lower() and not CobroCurriculum.objects.exists()


def test_precio_mandado_se_ignora(cliente_empleado, cv):
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), {**POST, "total": "1", "precio": "1"})
    assert CobroCurriculum.objects.get().total == Decimal("300")


def test_cobrar_en_curriculum_nuevo(cliente_empleado):
    r = cliente_empleado.post(reverse("curriculos:nuevo"), {**POST, "accion": "cobrar"})
    cv = unico_cv()
    assert r["Location"] == reverse("curriculos:editar", args=[cv.pk]) and cv.cobros.count() == 1


def test_anulado_vuelve_a_pedir_cobro_y_solo_dueno(client, cliente_empleado, cv):
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST)
    c = CobroCurriculum.objects.get()
    assert cliente_empleado.post(reverse("curriculos:anular_cobro", args=[c.pk])).status_code == 403
    client.post(reverse("curriculos:anular_cobro", args=[c.pk]))
    c.refresh_from_db()
    assert c.anulada
    r = cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), POST, follow=True)
    assert "Cobra el servicio" in r.content.decode()


def test_precios_solo_dueno(client, cliente_empleado):
    assert cliente_empleado.get(reverse("curriculos:precios")).status_code == 403
    client.post(reverse("curriculos:precios"), {"precio_hacer": "350", "precio_actualizar": "175"})
    cfg = ConfigCurriculos.objects.get()
    assert (cfg.precio_hacer, cfg.precio_actualizar) == (Decimal("350"), Decimal("175"))


def test_editor_muestra_estado_del_cobro(cliente_empleado, cv):
    html = cliente_empleado.get(reverse("curriculos:editar", args=[cv.pk])).content.decode()
    assert "Servicio de currículum" in html and "RD$ 300.00" in html and "Cobrar servicio" in html
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST)
    html = cliente_empleado.get(reverse("curriculos:editar", args=[cv.pk])).content.decode()
    assert "Cobrado" in html
    lista = cliente_empleado.get(reverse("curriculos:lista")).content.decode()
    assert "Cobrado" in lista


# --- caja, por día y correo ----------------------------------------------------------------
def test_entra_en_la_caja_y_el_cuadre(cliente_empleado, cv, client):
    from cuadre import correo
    from trabajos.resumen import resumen_del_dia, resumen_por_dia
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), POST)
    assert resumen_del_dia().curriculos == Decimal("300")
    hoy = timezone.localdate()
    assert dict(resumen_por_dia(hoy, hoy))[hoy].curriculos == Decimal("300")
    d = correo.armar(hoy)
    assert d["categorias"]["Currículums"] == Decimal("300")
    assert "Currículums" in client.get(reverse("trabajos:por_dia")).content.decode()
    assert "Currículums" in client.get(reverse("papeleria:vender")).content.decode()
