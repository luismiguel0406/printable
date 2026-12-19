import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.urls import reverse




pytestmark = pytest.mark.django_db


def _nav(html):
    return html[html.index("<nav"):html.index("</nav>")]


def test_menu_documentos_reune_curriculums_y_cartas(cliente_empleado):
    nav = _nav(cliente_empleado.get("/").content.decode())
    assert 'href="/documentos/"' in nav and ">Documentos<" in nav
    assert 'href="/curriculos/"' not in nav and 'href="/cartas/"' not in nav


@pytest.mark.parametrize("url", ["/documentos/", "/curriculos/", "/cartas/", "/cartas/nueva/"])
def test_documentos_queda_marcado(cliente_empleado, url):
    nav = _nav(cliente_empleado.get(url).content.decode())
    assert 'href="/documentos/" aria-current="page"' in nav


def test_pagina_documentos(cliente_empleado):
    almacen_cv.crear(cliente="Ana")
    almacen_cartas.crear(tipo="trabajo", persona="Rafael")
    html = cliente_empleado.get(reverse("documentos")).content.decode()
    for enlace in (reverse("curriculos:lista"), reverse("curriculos:nuevo"), reverse("cartas:lista"), reverse("cartas:nueva")):
        assert f'href="{enlace}"' in html
    assert "Currículums" in html and "Cartas" in html and "Falta cobrar: 1" in html
