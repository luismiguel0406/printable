"""Muro en la TV: se ve sin iniciar sesión (solo desde esta PC), anuncia logros nuevos y tiene su acceso directo."""
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse
from django.utils import timezone

from consolas import muro, servicios
from consolas.models import Cliente, Consola, Logro, LogroMuro

pytestmark = pytest.mark.django_db
RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def dueno(django_user_model):
    return django_user_model.objects.create_superuser("dueno", "", "x-clave-segura-1")


@pytest.fixture
def juego():
    ps = Consola.objects.create(nombre="PS5", precio_hora=Decimal("100"), precio_media_hora=Decimal("60"))
    juan = Cliente.objects.create(nombre="Juan Díaz")
    a = servicios.iniciar(ps, 60, cliente=juan)
    return a, juan


def test_muro_tv_sin_iniciar_sesion(cliente_anonimo):
    r = cliente_anonimo.get(reverse("consolas:muro_tv"))
    html = r.content.decode()
    assert r.status_code == 200 and "Muro de los logros" in html and "¡Victoria Perfecta!" in html
    assert 'href="/imprimir/' not in html and "Salir" not in html  # sin menú ni sesión


def test_lo_demas_sigue_pidiendo_sesion(cliente_anonimo):
    assert cliente_anonimo.get(reverse("consolas:lista")).status_code == 302
    assert cliente_anonimo.get(reverse("consolas:muro")).status_code == 302


def test_nuevos_logros_para_anunciar(cliente_anonimo, juego):
    a, juan = juego
    antes = timezone.now() - timedelta(seconds=1)
    muro.dar(LogroMuro.objects.get(nombre="Goleada Humillante"), a, [], None)
    Logro.objects.create(cliente=juan, codigo="racha_4", fecha=timezone.now())
    Logro.objects.create(cliente=juan, codigo="bienvenida", fecha=antes - timedelta(hours=1))  # viejo
    datos = cliente_anonimo.get(reverse("consolas:muro_tv_nuevos"), {"desde": antes.timestamp()}).json()
    titulos = [e["titulo"] for e in datos["eventos"]]
    assert titulos == ["Goleada Humillante", "Racha 4 semanas"] and datos["eventos"][0]["cliente"] == "Juan Díaz"
    assert "<svg" in datos["eventos"][0]["svg"] and datos["ahora"] > antes.timestamp()


def test_anulados_no_se_anuncian(cliente_anonimo, juego):
    a, _ = juego
    antes = timezone.now() - timedelta(seconds=1)
    muro.dar(LogroMuro.objects.get(nombre="Goleada Humillante"), a, [], None)
    muro.anular(a.cliente.logros_muro.get(), None)
    assert cliente_anonimo.get(reverse("consolas:muro_tv_nuevos"), {"desde": antes.timestamp()}).json()["eventos"] == []


def test_lanzador_elige_la_segunda_pantalla():
    import muro_tv

    principal = muro_tv.Monitor(0, 0, 1920, 1080, principal=True)
    tv = muro_tv.Monitor(1920, 0, 1366, 768, principal=False)
    assert muro_tv.elegir_pantalla([principal, tv]) == tv
    assert muro_tv.elegir_pantalla([principal]) == principal


def test_lanzador_abre_el_navegador_a_pantalla_completa_en_la_tv():
    import muro_tv

    args = muro_tv.argumentos("msedge.exe", "http://127.0.0.1:8000/consolas/muro/tv/", muro_tv.Monitor(1920, 0, 1366, 768, False), "C:/perfil")
    assert args[0] == "msedge.exe" and "--app=http://127.0.0.1:8000/consolas/muro/tv/" in args
    assert "--window-position=1920,0" in args and "--start-fullscreen" in args and "--user-data-dir=C:/perfil" in args
    assert "--autoplay-policy=no-user-gesture-required" in args


def test_lanzador_busca_edge_o_chrome():
    import muro_tv

    rutas = ["C:/edge/msedge.exe", "C:/chrome/chrome.exe"]
    assert muro_tv.buscar_navegador(rutas, existe=lambda p: p.endswith("chrome.exe")) == "C:/chrome/chrome.exe"
    assert muro_tv.buscar_navegador(rutas, existe=lambda p: False) is None


def test_instalador_crea_el_acceso_directo():
    iss = (RAIZ / "instalador" / "printable.iss").read_text(encoding="utf-8")
    assert "Muro en la TV" in iss and "muro_tv.py" in iss
