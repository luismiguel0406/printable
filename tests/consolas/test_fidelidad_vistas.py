from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from consolas.models import Alquiler, Cliente, Consola

pytestmark = pytest.mark.django_db


@pytest.fixture
def ps():
    return Consola.objects.create(nombre="PS5", precio_hora=Decimal("100"), precio_media_hora=Decimal("60"))


@pytest.fixture
def ana():
    return Cliente.objects.create(nombre="Ana Pérez", telefono="8095550142", minutos=180)


def iniciar(c, consola, **datos):
    return c.post(reverse("consolas:iniciar", args=[consola.pk]), {"minutos": 60, **datos}, follow=True)


def vencer(a, minutos=None):
    minutos = minutos or a.minutos
    inicio = timezone.now() - timedelta(minutes=minutos + 1)
    Alquiler.objects.filter(pk=a.pk).update(inicio=inicio, fin=inicio + timedelta(minutes=minutos))


def test_iniciar_con_telefono_de_cliente(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps, telefono="809-555-0142")
    assert Alquiler.objects.get().cliente == ana


def test_iniciar_registra_cliente_nuevo(cliente_empleado, ps):
    iniciar(cliente_empleado, ps, telefono="8291234567", nombre="Juan Díaz")
    assert Alquiler.objects.get().cliente.nombre == "Juan Díaz"


def test_cliente_nuevo_sin_nombre_no_inicia(cliente_empleado, ps):
    r = iniciar(cliente_empleado, ps, telefono="8291234567")
    assert not Alquiler.objects.exists() and "escribe su nombre" in r.content.decode()


def test_usar_hora_gratis(cliente_empleado, ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(gratis=1)
    iniciar(cliente_empleado, ps, telefono=ana.telefono, premio="1")
    a = Alquiler.objects.get()
    assert a.premio and a.total == 0


def test_ficha_muestra_progreso_y_hora_gratis(cliente_empleado, ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(gratis=1)
    html = cliente_empleado.get(reverse("consolas:ficha"), {"telefono": "8095550142", "consola": ps.pk}).content.decode()
    assert "Ana Pérez" in html and "3 de 5 h" in html and "Usar hora gratis" in html


def test_ficha_de_cliente_nuevo_pide_nombre(cliente_empleado, ps):
    html = cliente_empleado.get(reverse("consolas:ficha"), {"telefono": "8291234567", "consola": ps.pk}).content.decode()
    assert 'name="nombre"' in html


def test_tarjeta_ocupada_muestra_cliente(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps, telefono=ana.telefono)
    html = cliente_empleado.get(reverse("consolas:tarjetas")).content.decode()
    assert "Ana Pérez" in html and "3 de 5 h" in html


def test_terminar_dice_lo_sumado(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps, telefono=ana.telefono)
    a = Alquiler.objects.get()
    vencer(a)
    r = cliente_empleado.post(reverse("consolas:terminar", args=[a.pk]), follow=True)
    assert "Ana Pérez: +1 h (4 de 5 h)" in r.content.decode()


def test_completar_tarjeta_avisa_hora_gratis(cliente_empleado, ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(minutos=240)
    iniciar(cliente_empleado, ps, telefono=ana.telefono)
    a = Alquiler.objects.get()
    vencer(a)
    r = cliente_empleado.post(reverse("consolas:terminar", args=[a.pk]))
    assert "evento=gratis" in r.url and f"consola={ps.pk}" in r.url  # el «+1 HORA GRATIS» sale en esa consola
    r = cliente_empleado.get(r.url)
    assert "completó su tarjeta" in r.content.decode()


def test_asignar_durante_el_juego(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps)
    a = Alquiler.objects.get()
    cliente_empleado.post(reverse("consolas:asignar", args=[a.pk]), {"telefono": ana.telefono})
    a.refresh_from_db()
    assert a.cliente == ana


def test_terminados_hoy_sin_cliente_se_listan_y_asignan(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps)
    a = Alquiler.objects.get()
    vencer(a)
    cliente_empleado.post(reverse("consolas:terminar", args=[a.pk]))
    assert "Terminados hoy sin cliente" in cliente_empleado.get(reverse("consolas:lista")).content.decode()
    cliente_empleado.post(reverse("consolas:asignar", args=[a.pk]), {"telefono": ana.telefono})
    ana.refresh_from_db()
    assert ana.minutos == 240


def test_aviso_black_y_entregada(cliente_empleado, ana):
    Cliente.objects.filter(pk=ana.pk).update(plan="black", aviso_black=True)
    assert "subió a Plan Black" in cliente_empleado.get(reverse("consolas:lista")).content.decode()
    cliente_empleado.post(reverse("consolas:entregada", args=[ana.pk]))
    ana.refresh_from_db()
    assert not ana.aviso_black


def test_lista_de_clientes_con_buscador(cliente_empleado, ana):
    Cliente.objects.create(nombre="Pedro", telefono="8090001111")
    html = cliente_empleado.get(reverse("consolas:clientes"), {"q": "ana"}).content.decode()
    assert "Ana Pérez" in html and "Pedro" not in html


def test_solo_el_dueno_corrige_clientes(client, cliente_empleado, ana):
    url = reverse("consolas:cliente_editar", args=[ana.pk])
    datos = {"nombre": "Ana P.", "telefono": ana.telefono, "plan": "black", "minutos": 0, "gratis": 2}
    assert cliente_empleado.post(url, datos).status_code in (302, 403)
    ana.refresh_from_db()
    assert ana.plan == "club"
    client.post(url, datos)
    ana.refresh_from_db()
    assert ana.plan == "black" and ana.gratis == 2


def test_telefono_legible(ana):
    assert ana.telefono_legible == "809-555-0142"
