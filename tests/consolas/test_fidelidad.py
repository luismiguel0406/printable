"""Fidelización: Club 5+1 (nuevos) y Plan Black (frecuentes)."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from consolas import fidelidad, servicios
from consolas.models import Alquiler, Cliente, Consola, TarjetaCompletada

pytestmark = pytest.mark.django_db


@pytest.fixture
def ps():
    return Consola.objects.create(nombre="PS5", precio_hora=Decimal("100"), precio_media_hora=Decimal("60"))


@pytest.fixture
def ana():
    return Cliente.objects.create(nombre="Ana Pérez", telefono="8095550142")


def jugar(consola, cliente, minutos, premio=False, hace=None):
    """Alquiler que ya venció y se termina (cobra todo lo contratado)."""
    a = servicios.iniciar(consola, minutos, cliente=cliente, premio=premio)
    inicio = timezone.now() - timedelta(minutes=minutos + 1)
    Alquiler.objects.filter(pk=a.pk).update(inicio=inicio, fin=inicio + timedelta(minutes=minutos))
    a.refresh_from_db()
    servicios.terminar(a)
    cliente.refresh_from_db()
    return a


def test_telefono_solo_digitos():
    assert fidelidad.normalizar_telefono("(809) 555-0142") == "8095550142"


def test_cliente_nuevo_empieza_en_club(ana):
    assert ana.plan == "club" and fidelidad.meta(ana.plan) == 300 and fidelidad.meta("black") == 240


def test_suma_lo_cobrado_al_terminar(ps, ana):
    a = jugar(ps, ana, 90)
    assert ana.minutos == 90 and a.acreditado == 90


def test_terminar_antes_suma_solo_lo_cobrado(ps, ana):
    a = servicios.iniciar(ps, 120, cliente=ana)
    Alquiler.objects.filter(pk=a.pk).update(inicio=timezone.now() - timedelta(minutes=40))
    a.refresh_from_db()
    servicios.terminar(a)
    ana.refresh_from_db()
    assert ana.minutos == 60  # 40 min jugados = 2 bloques de 30


def test_sin_cliente_no_suma_nada(ps):
    a = servicios.iniciar(ps, 60)
    servicios.terminar(a)
    assert a.acreditado == 0


def test_completar_tarjeta_da_hora_gratis_y_sobrante_pasa(ps, ana):
    jugar(ps, ana, 240)
    jugar(ps, ana, 120)
    assert ana.gratis == 1 and ana.minutos == 60 and TarjetaCompletada.objects.filter(cliente=ana).count() == 1


def test_dos_tarjetas_en_60_dias_sube_a_black_y_conserva_horas(ps, ana):
    jugar(ps, ana, 300)
    jugar(ps, ana, 300)
    jugar(ps, ana, 180)
    assert ana.plan == "black" and ana.aviso_black and ana.gratis == 2 and ana.minutos == 180
    jugar(ps, ana, 60)
    assert ana.gratis == 3 and ana.minutos == 0  # en Black la tarjeta es de 4 h


def test_tarjeta_vieja_no_cuenta_para_subir(ps, ana):
    jugar(ps, ana, 300)
    TarjetaCompletada.objects.update(fecha=timezone.now() - timedelta(days=61))
    jugar(ps, ana, 300)
    assert ana.plan == "club"


def test_hora_gratis_cuesta_cero_y_no_suma(ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(gratis=1)
    ana.refresh_from_db()
    a = jugar(ps, ana, 60, premio=True)
    assert a.total == 0 and a.premio and ana.gratis == 0 and ana.minutos == 0


def test_sin_hora_gratis_no_se_puede_usar(ps, ana):
    with pytest.raises(fidelidad.SinHoraGratis):
        servicios.iniciar(ps, 60, cliente=ana, premio=True)


def test_premio_extendido_cobra_y_suma_solo_lo_extra(ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(gratis=1)
    ana.refresh_from_db()
    a = servicios.iniciar(ps, 60, cliente=ana, premio=True)
    servicios.extender(a, 30)
    assert a.total == Decimal("60")
    inicio = timezone.now() - timedelta(minutes=91)
    Alquiler.objects.filter(pk=a.pk).update(inicio=inicio, fin=inicio + timedelta(minutes=90))
    a.refresh_from_db()
    servicios.terminar(a)
    ana.refresh_from_db()
    assert ana.minutos == 30 and a.total == Decimal("60")


def test_premio_no_baja_de_una_hora(ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(gratis=1)
    a = servicios.iniciar(ps, 90, cliente=Cliente.objects.get(pk=ana.pk), premio=True)
    assert servicios.restar(a, 30) and not servicios.restar(a, 30)


def test_premio_terminado_enseguida_devuelve_la_hora(ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(gratis=1)
    a = servicios.iniciar(ps, 60, cliente=Cliente.objects.get(pk=ana.pk), premio=True)
    servicios.terminar(a)
    ana.refresh_from_db()
    assert ana.gratis == 1


def test_cancelar_descuenta_lo_sumado(ps, ana):
    a = jugar(ps, ana, 300)
    assert ana.gratis == 1
    servicios.terminar(a, "cancelado")
    ana.refresh_from_db()
    assert ana.gratis == 0 and ana.minutos == 0


def test_asignar_activo_suma_al_terminar(ps, ana):
    a = servicios.iniciar(ps, 60)
    assert servicios.asignar(a, ana) is not None
    inicio = timezone.now() - timedelta(minutes=61)
    Alquiler.objects.filter(pk=a.pk).update(inicio=inicio, fin=inicio + timedelta(minutes=60))
    a.refresh_from_db()
    servicios.terminar(a)
    ana.refresh_from_db()
    assert ana.minutos == 60


def test_asignar_terminado_hoy_suma_enseguida(ps, ana):
    a = servicios.iniciar(ps, 60)
    inicio = timezone.now() - timedelta(minutes=61)
    Alquiler.objects.filter(pk=a.pk).update(inicio=inicio, fin=inicio + timedelta(minutes=60))
    a.refresh_from_db()
    servicios.terminar(a)
    assert servicios.asignar(a, ana) is not None
    ana.refresh_from_db()
    assert ana.minutos == 60


def test_no_se_asigna_dos_veces_ni_de_ayer(ps, ana):
    otro = Cliente.objects.create(nombre="Otro", telefono="8090000000")
    a = servicios.iniciar(ps, 60, cliente=ana)
    assert servicios.asignar(a, otro) is None
    b = Alquiler.objects.create(consola=ps, inicio=timezone.now() - timedelta(days=1), fin=timezone.now() - timedelta(days=1),
                                minutos=60, total=100, estado="terminado", terminado_en=timezone.now() - timedelta(days=1))
    assert servicios.asignar(b, otro) is None


def test_buscar_o_crear(db):
    c, nuevo = fidelidad.buscar_o_crear("809-555-0142", "Ana")
    assert nuevo and c.telefono == "8095550142"
    c2, nuevo2 = fidelidad.buscar_o_crear("8095550142", "")
    assert c2 == c and not nuevo2
    with pytest.raises(fidelidad.FaltaNombre):
        fidelidad.buscar_o_crear("8091112222", "")
