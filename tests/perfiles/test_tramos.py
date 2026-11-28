from decimal import Decimal

import pytest

from perfiles import servicios
from perfiles.models import TramoPrecio
from perfiles.tramos import tramo_para

pytestmark = pytest.mark.django_db


def precios(perfil, tipo):
    return [(t.nombre, t.hasta, t.precio) for t in perfil.tramos.filter(tipo=tipo)]


def test_perfil_nuevo_arranca_con_tramos_de_cyberplanet(perfil):
    assert precios(perfil, "negro") == [("Texto B/N", 21, 20), ("Texto/Foto", 50, 25),
                                        ("Foto grande B/N", 75, 35), ("Pleno B/N", 100, 40)]
    assert precios(perfil, "color") == [("Varias imágenes", 25, 35), ("Medio color", 50, 45),
                                        ("Semi completo", 80, 60), ("Completo", 100, 70)]


@pytest.mark.parametrize("pct,nombre", [(0, "Varias imágenes"), (25, "Varias imágenes"), (25.2, "Medio color"),
                                        (80, "Semi completo"), (100, "Completo"), (150, "Completo")])
def test_tramo_de_color(perfil, pct, nombre):
    assert tramo_para(perfil, pct, con_color=True).nombre == nombre


def test_pagina_sin_color_usa_tabla_negro(perfil):
    assert tramo_para(perfil, 40, con_color=False).nombre == "Texto/Foto"


def test_perfil_bn_usa_negro_aunque_la_pagina_tenga_color(perfil_bn_carta):
    t = tramo_para(perfil_bn_carta, 90, con_color=True)
    assert (t.tipo, t.precio) == ("negro", Decimal("40"))


def test_tabla_vacia_da_error_claro(perfil):
    perfil.tramos.filter(tipo="color").delete()
    with pytest.raises(KeyError, match="no tiene precios de color"):
        tramo_para(perfil, 30, con_color=True)


def test_duplicar_copia_los_tramos(perfil):
    TramoPrecio.objects.filter(perfil=perfil, nombre="Completo").update(precio=Decimal("90"))
    copia = servicios.duplicar(perfil, "Copia")
    assert precios(copia, "color") == precios(perfil, "color")
    assert copia.tramos.count() == 8
