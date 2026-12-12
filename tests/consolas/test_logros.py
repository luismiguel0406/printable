"""Logros: Recluta, Racha, Bienvenida, horas y logro del mes."""
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from consolas import fidelidad, logros, servicios
from consolas.models import Alquiler, Cliente, Consola, Logro

pytestmark = pytest.mark.django_db

LUNES = timezone.make_aware(datetime(2026, 11, 30, 18, 0))  # lunes


@pytest.fixture
def ps():
    return Consola.objects.create(nombre="PS5", precio_hora=Decimal("100"), precio_media_hora=Decimal("60"))


@pytest.fixture
def juan():
    return Cliente.objects.create(nombre="Juan Díaz")


def visita(consola, cliente, cuando, minutos=60):
    """Alquiler terminado y cobrado en `cuando` (sin pasar por las reglas)."""
    return Alquiler.objects.create(consola=consola, cliente=cliente, inicio=cuando - timedelta(minutes=minutos), fin=cuando,
                                   minutos=minutos, total=100, estado="terminado", terminado_en=cuando, acreditado=minutos)


def codigos(cliente):
    return set(Logro.objects.filter(cliente=cliente).values_list("codigo", flat=True))


def test_primera_visita_da_bienvenida(ps, juan):
    visita(ps, juan, LUNES)
    eventos = logros.evaluar(juan, LUNES)
    assert "bienvenida" in codigos(juan) and [e["titulo"] for e in eventos] == ["Bienvenida"]
    assert logros.evaluar(juan, LUNES) == []  # una sola vez


def test_recluta_cuando_el_amigo_vuelve_otro_dia(ps, juan):
    pedro = Cliente.objects.create(nombre="Pedro", referido_por=juan)
    visita(ps, pedro, LUNES)
    visita(ps, pedro, LUNES + timedelta(hours=2))  # mismo día: no cuenta
    logros.evaluar(pedro, LUNES + timedelta(hours=2))
    juan.refresh_from_db()
    assert juan.regalo_min == 0
    visita(ps, pedro, LUNES + timedelta(days=1))
    eventos = logros.evaluar(pedro, LUNES + timedelta(days=1))
    juan.refresh_from_db()
    assert juan.regalo_min == 30 and "recluta" in codigos(juan)
    assert any(e["cliente"] == "Juan Díaz" and "30 min" in e["texto"] for e in eventos)
    logros.evaluar(pedro, LUNES + timedelta(days=2))
    juan.refresh_from_db()
    assert juan.regalo_min == 30  # cada amigo paga una sola vez


def test_cada_amigo_nuevo_paga_y_tres_dan_recluta_x3(ps, juan):
    for i in range(3):
        amigo = Cliente.objects.create(nombre=f"Amigo {i}", referido_por=juan)
        visita(ps, amigo, LUNES)
        visita(ps, amigo, LUNES + timedelta(days=1))
        logros.evaluar(amigo, LUNES + timedelta(days=1))
    juan.refresh_from_db()
    assert juan.regalo_min == 90 and {"recluta", "recluta_3"} <= codigos(juan)


def test_racha_de_semanas(ps, juan):
    for semana in range(4):
        visita(ps, juan, LUNES - timedelta(weeks=semana))
    assert logros.racha(juan, LUNES) == 4
    assert logros.racha(juan, LUNES + timedelta(days=6)) == 4  # la semana en curso aún no termina
    assert logros.racha(juan, LUNES + timedelta(days=8)) == 4  # semana siguiente: aún puede venir
    assert logros.racha(juan, LUNES + timedelta(days=15)) == 0  # pasó una semana completa sin venir


def test_racha_4_da_30_min(ps, juan):
    for semana in range(4):
        visita(ps, juan, LUNES - timedelta(weeks=semana))
    logros.evaluar(juan, LUNES)
    juan.refresh_from_db()
    assert {"racha_2", "racha_4"} <= codigos(juan) and juan.regalo_min == 30


def test_horas_jugadas(ps, juan):
    visita(ps, juan, LUNES, minutos=600)
    logros.evaluar(juan, LUNES)
    assert "horas_10" in codigos(juan) and "horas_50" not in codigos(juan)


def test_logro_del_mes_con_3_dias(ps, juan):
    for d in range(3):
        visita(ps, juan, LUNES - timedelta(days=d))
    logros.evaluar(juan, LUNES)
    assert "mes-202611" in codigos(juan)


def test_usar_30_min_gratis(ps, juan):
    Cliente.objects.filter(pk=juan.pk).update(regalo_min=30)
    juan.refresh_from_db()
    a = servicios.iniciar(ps, 30, cliente=juan, regalo=True)
    juan.refresh_from_db()
    assert a.total == 0 and a.minutos_gratis == 30 and juan.regalo_min == 0
    servicios.extender(a, 30)
    assert a.total == Decimal("60")


def test_sin_30_min_no_se_puede(ps, juan):
    with pytest.raises(fidelidad.SinHoraGratis):
        servicios.iniciar(ps, 30, cliente=juan, regalo=True)


def test_regalo_terminado_enseguida_se_devuelve(ps, juan):
    Cliente.objects.filter(pk=juan.pk).update(regalo_min=30)
    a = servicios.iniciar(ps, 30, cliente=Cliente.objects.get(pk=juan.pk), regalo=True)
    servicios.terminar(a)
    juan.refresh_from_db()
    assert juan.regalo_min == 30


def test_terminar_evalua_logros(ps, juan):
    a = servicios.iniciar(ps, 60, cliente=juan)
    inicio = timezone.now() - timedelta(minutes=61)
    Alquiler.objects.filter(pk=a.pk).update(inicio=inicio, fin=inicio + timedelta(minutes=60))
    a.refresh_from_db()
    servicios.terminar(a)
    assert [e["titulo"] for e in a.logros_nuevos] == ["Bienvenida"]


def test_vitrina_con_bloqueados_y_pistas(ps, juan):
    visita(ps, juan, LUNES)
    logros.evaluar(juan, LUNES)
    v = {i["codigo"]: i for i in logros.vitrina(juan, LUNES)}
    assert v["bienvenida"]["ganado"] and not v["recluta"]["ganado"] and v["racha_2"]["pista"]
