"""Pausar una consola: el tiempo se detiene, no se cobra y sigue donde quedó."""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from consolas import servicios
from consolas.models import Alquiler, Consola


class Reloj:
    def __init__(self):
        self.ahora = timezone.localtime().replace(hour=12, minute=0, second=0, microsecond=0)

    def pasan(self, minutos):
        self.ahora += timedelta(minutes=minutos)


@pytest.fixture
def reloj(monkeypatch):
    r = Reloj()
    monkeypatch.setattr(timezone, "now", lambda: r.ahora)
    return r


@pytest.fixture
def ps(db):
    return Consola.objects.create(nombre="PlayStation 1", precio_hora=Decimal("100"), precio_media_hora=Decimal("60"))


@pytest.fixture
def alquiler(ps, reloj):
    return servicios.iniciar(ps, 60)


def pedir(cliente, accion, a, **datos):
    return cliente.post(reverse(f"consolas:{accion}", args=[a.pk]), datos, follow=True)


def falta(a, reloj):
    a.refresh_from_db()
    return (a.fin - reloj.ahora).total_seconds() / 60


def test_al_reanudar_queda_el_mismo_tiempo(cliente_empleado, alquiler, reloj):
    reloj.pasan(20)
    html = pedir(cliente_empleado, "pausar", alquiler).content.decode()
    assert "En pausa desde las 12:20" in html and "Reanudar" in html
    reloj.pasan(45)  # más de lo que quedaba: en pausa no se acaba
    pedir(cliente_empleado, "reanudar", alquiler)
    assert falta(alquiler, reloj) == 40
    assert alquiler.pausado_desde is None and alquiler.pausas == 1 and alquiler.pausado == timedelta(minutes=45)
    assert alquiler.total == Decimal("100") and alquiler.minutos == 60


def test_varias_pausas_se_suman(cliente_empleado, alquiler, reloj):
    for _ in range(3):
        reloj.pasan(5)
        pedir(cliente_empleado, "pausar", alquiler)
        reloj.pasan(10)
        pedir(cliente_empleado, "reanudar", alquiler)
    assert falta(alquiler, reloj) == 45
    assert alquiler.pausas == 3 and alquiler.pausado == timedelta(minutes=30)


def test_dos_clics_no_mueven_la_pausa(cliente_empleado, alquiler, reloj):
    reloj.pasan(10)
    pedir(cliente_empleado, "pausar", alquiler)
    reloj.pasan(5)
    assert "ya estaba en pausa" in pedir(cliente_empleado, "pausar", alquiler).content.decode()
    pedir(cliente_empleado, "reanudar", alquiler)
    reloj.pasan(5)
    assert "no estaba en pausa" in pedir(cliente_empleado, "reanudar", alquiler).content.decode()
    assert falta(alquiler, reloj) == 45 and alquiler.pausas == 1


def test_dos_ventanas_reanudan_a_la_vez(alquiler, reloj):
    """Las dos leyeron la consola en pausa: el tiempo se corre una sola vez."""
    reloj.pasan(10)
    servicios.pausar(alquiler)
    una, otra = Alquiler.objects.get(), Alquiler.objects.get()
    reloj.pasan(10)
    assert servicios.reanudar(una) and not servicios.reanudar(otra)
    assert falta(alquiler, reloj) == 50 and otra.fin == alquiler.fin


def test_no_se_pausa_si_ya_se_acabo_el_tiempo(cliente_empleado, alquiler, reloj):
    reloj.pasan(61)
    assert "se acabó el tiempo" in pedir(cliente_empleado, "pausar", alquiler).content.decode()
    alquiler.refresh_from_db()
    assert alquiler.pausado_desde is None


def test_terminar_en_pausa_cobra_solo_lo_jugado(cliente_empleado, alquiler, reloj):
    reloj.pasan(20)
    pedir(cliente_empleado, "pausar", alquiler)
    reloj.pasan(90)
    html = pedir(cliente_empleado, "terminar", alquiler).content.decode()
    alquiler.refresh_from_db()
    assert alquiler.estado == "terminado" and alquiler.minutos == 30 and alquiler.total == Decimal("60")
    assert alquiler.pausado_desde is None and alquiler.pausado == timedelta(minutes=90)
    assert "1 h 30 min en pausa" in html


def test_terminar_despues_de_una_pausa_no_cobra_la_pausa(cliente_empleado, alquiler, reloj):
    reloj.pasan(10)
    pedir(cliente_empleado, "pausar", alquiler)
    reloj.pasan(30)
    pedir(cliente_empleado, "reanudar", alquiler)
    reloj.pasan(10)  # jugó 20 minutos en total, aunque pasaron 50
    pedir(cliente_empleado, "terminar", alquiler)
    alquiler.refresh_from_db()
    assert alquiler.minutos == 30 and alquiler.total == Decimal("60")


def test_los_2_minutos_de_gracia_son_de_juego(cliente_empleado, alquiler, reloj):
    reloj.pasan(1)
    pedir(cliente_empleado, "pausar", alquiler)
    reloj.pasan(20)
    pedir(cliente_empleado, "terminar", alquiler)
    alquiler.refresh_from_db()
    assert alquiler.total == 0


def test_sumar_y_quitar_tiempo_en_pausa(cliente_empleado, alquiler, reloj):
    reloj.pasan(20)
    pedir(cliente_empleado, "pausar", alquiler)
    reloj.pasan(120)  # la hora final vieja ya pasó, pero quedaban 40 minutos
    pedir(cliente_empleado, "extender", alquiler, minutos=30)
    pedir(cliente_empleado, "reanudar", alquiler)
    assert falta(alquiler, reloj) == 70 and alquiler.total == Decimal("160")
    pedir(cliente_empleado, "pausar", alquiler)
    reloj.pasan(5)
    pedir(cliente_empleado, "restar", alquiler, minutos=30)
    pedir(cliente_empleado, "reanudar", alquiler)
    assert falta(alquiler, reloj) == 40 and alquiler.total == Decimal("100")


def test_en_pausa_la_consola_sigue_ocupada(cliente_empleado, alquiler, ps, reloj):
    servicios.pausar(alquiler)
    assert servicios.iniciar(ps, 30) is None


def test_no_se_pausa_un_alquiler_terminado(cliente_empleado, alquiler, reloj):
    reloj.pasan(10)
    pedir(cliente_empleado, "terminar", alquiler)
    assert cliente_empleado.post(reverse("consolas:pausar", args=[alquiler.pk])).status_code == 404


def test_solo_por_post(cliente_empleado, alquiler):
    assert cliente_empleado.get(reverse("consolas:pausar", args=[alquiler.pk])).status_code == 405


def test_la_tarjeta_congela_el_reloj(cliente_empleado, alquiler, reloj):
    reloj.pasan(10)
    html = cliente_empleado.get(reverse("consolas:tarjetas")).content.decode()
    assert "Pausar" in html and "data-pausa" not in html
    servicios.pausar(alquiler)
    html = cliente_empleado.get(reverse("consolas:tarjetas")).content.decode()
    assert re.search(r'class="consola ocupada en-pausa"', html) and f'data-pausa="{timezone.localtime(reloj.ahora).isoformat()}"' in html
    reloj.pasan(30)
    servicios.reanudar(Alquiler.objects.get())
    # La barra de vida mide el tiempo de juego: el inicio se corre lo que duró la pausa.
    html = cliente_empleado.get(reverse("consolas:tarjetas")).content.decode()
    assert f'data-inicio="{(timezone.localtime(alquiler.inicio) + timedelta(minutes=30)).isoformat()}"' in html


def test_el_dueno_ve_las_pausas(client, alquiler, reloj):
    from cuadre import correo

    reloj.pasan(10)
    servicios.pausar(alquiler)
    reloj.pasan(25)
    datos = correo.armar(timezone.localdate())  # en pausa todavía: también cuenta
    _, texto, html = correo.componer(datos)
    assert "1 pausa (25 min)" in texto and "1 pausa (25 min)" in html
    servicios.reanudar(alquiler)
    assert "25 min en pausa" in client.get(reverse("trabajos:historial")).content.decode()


def test_sin_pausas_el_correo_no_las_menciona(alquiler, reloj):
    from cuadre import correo

    assert "pausa" not in "".join(correo.componer(correo.armar(timezone.localdate())))
