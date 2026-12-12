"""Muro de los logros: logros de juego dados a mano, El Viciado del Barrio y la pantalla del muro."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from consolas import logros, muro, servicios
from consolas.models import Alquiler, Cliente, Consola, LogroDado, LogroMuro

pytestmark = pytest.mark.django_db


@pytest.fixture
def ps():
    return Consola.objects.create(nombre="PS5", precio_hora=Decimal("100"), precio_media_hora=Decimal("60"))


@pytest.fixture
def juan():
    return Cliente.objects.create(nombre="Juan Díaz", minutos=60)


@pytest.fixture
def perfect():
    return LogroMuro.objects.get(nombre="¡Victoria Perfecta!")


def test_catalogo_inicial_con_los_logros_de_luis():
    nombres = set(LogroMuro.objects.values_list("nombre", flat=True))
    assert {"¡Victoria Perfecta!", "Combo Infinito", "El Rey de la Pista", "Goleada Humillante",
            "Volante de Oro", "Estrellas Michelin", "El Inmortal"} <= nombres
    assert LogroMuro.objects.get(nombre="El Rey de la Pista").premio_tipo == "sello"
    assert LogroMuro.objects.get(nombre="Estrellas Michelin").equipo


def test_dar_logro_suma_minutos(ps, juan, perfect, django_user_model):
    a = servicios.iniciar(ps, 60, cliente=juan)
    eventos = muro.dar(perfect, a, [], django_user_model.objects.create_user("caja"))
    juan.refresh_from_db()
    assert juan.regalo_min == 15 and eventos[0]["titulo"] == "¡Victoria Perfecta!" and "15 min" in eventos[0]["texto"]


def test_sello_suma_una_hora_a_la_tarjeta(ps, juan, django_user_model):
    a = servicios.iniciar(ps, 60, cliente=juan)
    muro.dar(LogroMuro.objects.get(nombre="El Rey de la Pista"), a, [], None)
    juan.refresh_from_db()
    assert juan.minutos == 120


def test_una_vez_por_dia(ps, juan, perfect):
    a = servicios.iniciar(ps, 60, cliente=juan)
    muro.dar(perfect, a, [], None)
    with pytest.raises(muro.YaLoTiene):
        muro.dar(perfect, a, [], None)


def test_equipo_premia_a_los_companeros(ps, juan):
    ana = Cliente.objects.create(nombre="Ana")
    a = servicios.iniciar(ps, 60, cliente=juan)
    muro.dar(LogroMuro.objects.get(nombre="Estrellas Michelin"), a, [ana], None)
    assert LogroDado.objects.count() == 2
    ana.refresh_from_db()
    assert ana.regalo_min == 30


def test_solo_consola_rentada_con_cliente(ps, perfect):
    a = servicios.iniciar(ps, 60)
    with pytest.raises(muro.SinCliente):
        muro.dar(perfect, a, [], None)


def test_anular_quita_el_premio(ps, juan, perfect):
    a = servicios.iniciar(ps, 60, cliente=juan)
    muro.dar(perfect, a, [], None)
    muro.anular(LogroDado.objects.get(), None)
    juan.refresh_from_db()
    assert juan.regalo_min == 0 and LogroDado.objects.get().anulado


def test_viciado_del_barrio_con_3_horas_pagadas_el_mismo_dia(ps, juan):
    ahora = timezone.now()
    for h in (1, 2, 3):
        Alquiler.objects.create(consola=ps, cliente=juan, inicio=ahora - timedelta(minutes=10 * h), fin=ahora,
                                minutos=60, total=100, estado="terminado", terminado_en=ahora, acreditado=60)
    eventos = logros.evaluar(juan, ahora)
    juan.refresh_from_db()
    assert any(e["titulo"] == "El Viciado del Barrio" for e in eventos) and juan.regalo_min == 30
    assert logros.evaluar(juan, ahora) == []


def test_vista_dar_logro_y_celebrar(cliente_empleado, ps, juan, perfect):
    a = servicios.iniciar(ps, 60, cliente=juan)
    cliente_empleado.post(reverse("consolas:dar_logro", args=[a.pk]), {"logro": perfect.pk})
    assert LogroDado.objects.filter(cliente=juan).exists()
    assert "¡Victoria Perfecta!" in cliente_empleado.get(reverse("consolas:lista")).content.decode()


def test_vista_equipo_por_nombre(cliente_empleado, ps, juan):
    Cliente.objects.create(nombre="Ana López")
    a = servicios.iniciar(ps, 60, cliente=juan)
    logro = LogroMuro.objects.get(nombre="Estrellas Michelin")
    cliente_empleado.post(reverse("consolas:dar_logro", args=[a.pk]), {"logro": logro.pk, "companeros": ["ana lópez", "Nuevo Pana"]})
    assert set(LogroDado.objects.values_list("cliente__nombre", flat=True)) == {"Juan Díaz", "Ana López", "Nuevo Pana"}


def test_solo_el_dueno_anula_y_edita(client, cliente_empleado, ps, juan, perfect):
    a = servicios.iniciar(ps, 60, cliente=juan)
    muro.dar(perfect, a, [], None)
    dado = LogroDado.objects.get()
    assert cliente_empleado.post(reverse("consolas:anular_logro", args=[dado.pk])).status_code in (302, 403)
    dado.refresh_from_db()
    assert not dado.anulado
    html = client.get(reverse("consolas:muro_admin")).content.decode()
    assert "Logros dados hoy" in html and "Juan Díaz" in html
    client.post(reverse("consolas:anular_logro", args=[dado.pk]))
    dado.refresh_from_db()
    assert dado.anulado


def test_dueno_crea_un_logro(client):
    client.post(reverse("consolas:muro_logro_nuevo"), {"nombre": "Hat-trick", "juego": "EA FC", "mision": "Mete 3 goles",
                                                       "premio_tipo": "minutos", "premio_minutos": 15, "activo": "on", "orden": 9})
    assert LogroMuro.objects.filter(nombre="Hat-trick").exists()


def test_pantalla_del_muro(cliente_empleado, ps, juan, perfect):
    a = servicios.iniciar(ps, 60, cliente=juan)
    muro.dar(perfect, a, [], None)
    html = cliente_empleado.get(reverse("consolas:muro")).content.decode()
    assert "Muro de los logros" in html and "Gana una ronda" in html and "Juan Díaz" in html and "Líderes del mes" in html


def test_muro_muestra_los_logros_de_la_casa(cliente_empleado):
    html = cliente_empleado.get(reverse("consolas:muro")).content.decode()
    assert "Logros de la casa" in html and "Recluta" in html and "30 min gratis por cada amigo" in html and "El Viciado del Barrio" in html
