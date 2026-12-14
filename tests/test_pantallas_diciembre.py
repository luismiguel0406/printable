"""Ajustes de pantallas pedidos por Luis (13/12/2026)."""
import pytest
from django.contrib.messages import constants
from django.urls import reverse

from trabajos.models import Trabajo

pytestmark = pytest.mark.django_db


@pytest.fixture
def trabajo_subido(db, settings, tmp_path):
    return Trabajo.objects.create(nombre_original="foto.jpg", origen="subido", total_paginas=1)


def test_imprimir_tiene_quitar_para_cualquier_trabajo(client, trabajo_subido):
    html = client.get(f"/?trabajo={trabajo_subido.pk}").content.decode()
    assert reverse("trabajos:quitar", args=[trabajo_subido.pk]) in html and "Quitar" in html


def test_quitar_desde_imprimir_limpia_la_pantalla(client, trabajo_subido):
    r = client.post(reverse("trabajos:quitar", args=[trabajo_subido.pk]))
    trabajo_subido.refresh_from_db()
    assert trabajo_subido.estado == "descartado" and r.status_code == 302 and r.url == "/"


def test_historial_con_scroll_y_titulo_limpio(client):
    html = client.get(reverse("trabajos:historial")).content.decode()
    titulo = html[html.index("<title>"):html.index("</title>")]
    assert "<h2" not in titulo and "Fuera del sistema" not in titulo
    assert html.count('class="tabla-scroll') >= 3 and "Fuera del sistema" in html[html.index('<main'):]


def test_ventas_por_dia_con_botones_ordenados(client):
    html = client.get(reverse("trabajos:por_dia")).content.decode()
    assert 'class="volver"' in html and 'class="boton secundario boton-correo"' in html


def test_alertas_segun_el_tipo_y_con_cerrar(client, settings):
    from django.contrib.messages.storage.fallback import FallbackStorage  # noqa: F401

    s = client.session
    s.save()
    r = client.get(reverse("trabajos:imprimir"))
    assert r.status_code == 200
    from consolas.models import Consola
    c = Consola.objects.create(nombre="PS5", precio_hora=100, precio_media_hora=60)
    html = client.post(reverse("consolas:iniciar", args=[c.pk]), {"minutos": 7}, follow=True).content.decode()
    assert 'class="aviso aviso-error"' in html and 'class="cerrar-aviso"' in html
    html = client.post(reverse("consolas:iniciar", args=[c.pk]), {"minutos": 60}, follow=True).content.decode()
    assert 'class="aviso aviso-info"' in html


def test_imprimir_vacio_tiene_dos_cajas(client):
    html = client.get(reverse("trabajos:imprimir")).content.decode()
    assert 'id="zona"' in html and 'id="zona-hojas"' in html and f'action="{reverse("trabajos:hojas")}"' in html


def test_con_trabajo_cargado_se_esconden_las_cajas(client, trabajo_subido):
    html = client.get(f"/?trabajo={trabajo_subido.pk}").content.decode()
    assert 'id="zona"' not in html and 'id="zona-hojas"' not in html and 'class="barra-trabajo"' in html
