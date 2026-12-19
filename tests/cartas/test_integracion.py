from decimal import Decimal

import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.urls import reverse
from django.utils import timezone

from cartas.models import CobroCarta

pytestmark = pytest.mark.django_db


@pytest.fixture
def cobro():
    c = almacen_cartas.crear(tipo="trabajo", persona="Rafael Lantigua", empresa="G Soto Inventory", datos={})
    return CobroCarta.objects.create(carta_codigo=c.pk, tipo="trabajo", documento=c.persona, total=Decimal("200"))


def test_caja_por_dia_y_grafico(cobro, client):
    from cuadre.grafico import series
    from trabajos.resumen import resumen_del_dia, resumen_por_dia
    hoy = timezone.localdate()
    assert resumen_del_dia().cartas == Decimal("200") and resumen_del_dia().total == Decimal("200")
    assert resumen_por_dia(hoy, hoy)[0][1].cartas == Decimal("200")
    assert series(hoy, 7)["series"]["Cartas"][-1] == 200.0
    html = client.get(reverse("trabajos:por_dia")).content.decode()
    assert "<th class=\"numero\">Cartas</th>" in html
    CobroCarta.objects.update(anulada=True)
    assert resumen_del_dia().cartas == 0


def test_correo_del_cuadre(cobro):
    from cuadre import correo
    asunto, texto, html = correo.componer(correo.armar(timezone.localdate()))
    assert "Cartas" in texto and "200" in texto


def test_historial_solo_el_dueno(cobro, client, cliente_empleado):
    assert "Rafael Lantigua" in client.get(reverse("trabajos:historial")).content.decode()
    assert "Cartas cobradas" not in cliente_empleado.get(reverse("trabajos:historial")).content.decode()


def test_menu(cliente_empleado):
    assert 'href="/documentos/" aria-current="page"' in cliente_empleado.get(reverse("cartas:lista")).content.decode()
