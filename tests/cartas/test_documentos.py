import pytest
from django.urls import reverse

from cartas.models import Carta
from curriculos.models import Curriculum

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
    Curriculum.objects.create(cliente="Ana")
    Carta.objects.create(tipo="trabajo", persona="Rafael")
    html = cliente_empleado.get(reverse("documentos")).content.decode()
    for enlace in (reverse("curriculos:lista"), reverse("curriculos:nuevo"), reverse("cartas:lista"), reverse("cartas:nueva")):
        assert f'href="{enlace}"' in html
    assert "Currículums" in html and "Cartas" in html and "Falta cobrar: 1" in html
