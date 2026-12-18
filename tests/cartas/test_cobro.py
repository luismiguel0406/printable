from datetime import timedelta
from decimal import Decimal

import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.utils import timezone

from cartas import cobro
from cartas.models import CobroCarta, ConfigCartas

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def precio():
    ConfigCartas.objects.update_or_create(pk=1, defaults={"precio": Decimal("200")})


def carta(**datos):
    return almacen_cartas.crear(tipo="trabajo", persona="Ana", datos={"nombre": "Ana", **datos})


def test_primera_vez_se_cobra():
    c = carta()
    e = cobro.estado(c)
    assert not e.al_dia and e.precio == Decimal("200")
    hecho = cobro.cobrar(c, None)
    assert hecho.total == Decimal("200") and cobro.estado(c).al_dia


def test_reimprimir_sin_cambios_otro_dia_no_se_cobra():
    c = carta()
    cobro.cobrar(c, None)
    CobroCarta.objects.update(fecha=timezone.now() - timedelta(days=5))
    assert cobro.estado(c).al_dia and cobro.cobrar(c, None) is None


def test_cambios_del_mismo_dia_incluidos_y_otro_dia_se_cobran():
    c = carta()
    cobro.cobrar(c, None)
    c.datos["cargo"] = "Cajera"; c.save()
    assert cobro.estado(c).al_dia
    assert cobro.cobrar(c, None) is None                          # queda anotado lo pagado
    CobroCarta.objects.update(fecha=timezone.now() - timedelta(days=5))
    assert cobro.estado(c).al_dia                                 # sin cambios desde lo pagado
    c.datos["cargo"] = "Supervisora"; c.save()
    assert not cobro.estado(c).al_dia
    assert cobro.cobrar(c, None).total == Decimal("200")


def test_anulado_no_cuenta():
    c = carta()
    cobro.cobrar(c, None)
    CobroCarta.objects.update(anulada=True)
    assert not cobro.estado(c).al_dia


def test_sin_precio_no_cobra():
    ConfigCartas.objects.update(precio=0)
    with pytest.raises(cobro.SinPrecio):
        cobro.cobrar(carta(), None)


def test_sello_de_cartas_no_vale_como_curriculum():
    from curriculos import sello
    assert sello.leer(sello.ficha(5, "carta"), "carta") == "5"
    assert sello.leer(sello.ficha(5, "carta")) is None
    assert sello.leer(sello.ficha(5)) == "5"
