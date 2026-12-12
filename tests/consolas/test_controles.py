"""Varios controles: con 3 o más se cobra un extra por control; las horas se reparten entre los jugadores con nombre."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from consolas import logros, servicios
from consolas.models import Alquiler, Cliente, Consola

pytestmark = pytest.mark.django_db


@pytest.fixture
def sw():
    return Consola.objects.create(nombre="Switch", precio_hora=Decimal("120"), precio_media_hora=Decimal("70"),
                                  extra_control_hora=Decimal("40"), extra_control_media_hora=Decimal("25"))


@pytest.fixture
def ninos():
    return [Cliente.objects.create(nombre=n) for n in ("Leo", "Mía", "Sam", "Ian")]


def vencer_y_terminar(a):
    inicio = timezone.now() - timedelta(minutes=a.minutos + 1)
    Alquiler.objects.filter(pk=a.pk).update(inicio=inicio, fin=inicio + timedelta(minutes=a.minutos))
    a.refresh_from_db()
    servicios.terminar(a)


def test_uno_o_dos_controles_cuestan_lo_mismo(sw):
    assert servicios.iniciar(sw, 60, controles=2).total == Decimal("120")


def test_desde_el_tercero_cada_control_suma(sw):
    a = servicios.iniciar(sw, 90, controles=4)
    assert a.total == Decimal("120") + Decimal("70") + 2 * (Decimal("40") + Decimal("25"))


def test_cambiar_controles_recalcula(sw):
    a = servicios.iniciar(sw, 60, controles=2)
    servicios.cambiar_controles(a, 3)
    assert a.controles == 3 and a.total == Decimal("160")


def test_tiempo_se_reparte_entre_los_jugadores_con_nombre(sw, ninos):
    leo, mia, sam, ian = ninos
    a = servicios.iniciar(sw, 120, cliente=leo, controles=4, jugadores=[mia, sam, ian])
    vencer_y_terminar(a)
    for n in ninos:
        n.refresh_from_db()
        assert n.minutos == 30  # 2 h entre 4
    assert logros.horas_jugadas(mia) == 0 and logros.dias_de_visita(mia)


def test_si_solo_uno_tiene_nombre_se_lleva_todo(sw, ninos):
    leo = ninos[0]
    a = servicios.iniciar(sw, 60, cliente=leo, controles=2)
    vencer_y_terminar(a)
    leo.refresh_from_db()
    assert leo.minutos == 60


def test_cancelar_descuenta_a_todos(sw, ninos):
    leo, mia = ninos[:2]
    a = servicios.iniciar(sw, 60, cliente=leo, controles=2, jugadores=[mia])
    vencer_y_terminar(a)
    servicios.terminar(a, "cancelado")
    for n in (leo, mia):
        n.refresh_from_db()
        assert n.minutos == 0


def test_vista_iniciar_con_controles_y_jugadores(cliente_empleado, sw, ninos):
    leo = ninos[0]
    cliente_empleado.post(reverse("consolas:iniciar", args=[sw.pk]),
                          {"minutos": 60, "controles": 3, "cliente_id": leo.pk, "jugadores": ["Mía", "Pana Nuevo", ""]})
    a = Alquiler.objects.get()
    assert a.controles == 3 and a.total == Decimal("160")
    assert set(a.jugadores.values_list("nombre", flat=True)) == {"Mía", "Pana Nuevo"}


def test_tarjeta_muestra_controles_y_jugadores(cliente_empleado, sw, ninos):
    leo, mia = ninos[:2]
    servicios.iniciar(sw, 60, cliente=leo, controles=3, jugadores=[mia])
    html = cliente_empleado.get(reverse("consolas:tarjetas")).content.decode()
    assert "×3" in html and "Mía" in html and 'data-extra-hora="40' in html


def test_vista_cambiar_controles(cliente_empleado, sw):
    a = servicios.iniciar(sw, 60, controles=1)
    cliente_empleado.post(reverse("consolas:controles", args=[a.pk]), {"controles": 4})
    a.refresh_from_db()
    assert a.controles == 4 and a.total == Decimal("200")


def test_logro_del_muro_a_un_jugador_elegido(cliente_empleado, sw, ninos):
    from consolas.models import LogroDado, LogroMuro
    leo, mia = ninos[:2]
    a = servicios.iniciar(sw, 60, cliente=leo, controles=2, jugadores=[mia])
    cliente_empleado.post(reverse("consolas:dar_logro", args=[a.pk]),
                          {"logro": LogroMuro.objects.get(nombre="Volante de Oro").pk, "jugador": mia.pk})
    assert LogroDado.objects.get().cliente == mia


def test_mensaje_al_terminar_reparte(cliente_empleado, sw, ninos):
    leo, mia = ninos[:2]
    a = servicios.iniciar(sw, 60, cliente=leo, controles=2, jugadores=[mia])
    inicio = timezone.now() - timedelta(minutes=61)
    Alquiler.objects.filter(pk=a.pk).update(inicio=inicio, fin=inicio + timedelta(minutes=60))
    r = cliente_empleado.post(reverse("consolas:terminar", args=[a.pk]), follow=True)
    assert "Tiempo repartido entre 2: Leo: +30 min" in r.content.decode()


def test_administrar_muestra_y_guarda_el_control_extra(client, sw):
    html = client.get(reverse("consolas:administrar")).content.decode()
    assert f'name="c{sw.pk}-extra_control_hora"' in html
    client.post(reverse("consolas:editar", args=[sw.pk]), {f"c{sw.pk}-nombre": "Switch", f"c{sw.pk}-precio_hora": "120",
                f"c{sw.pk}-precio_media_hora": "70", f"c{sw.pk}-extra_control_hora": "50", f"c{sw.pk}-extra_control_media_hora": "30"})
    sw.refresh_from_db()
    assert sw.extra_control_hora == 50 and sw.extra_control_media_hora == 30
