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
    iniciar(cliente_empleado, ps, cliente="809-555-0142")
    assert Alquiler.objects.get().cliente == ana


def test_iniciar_registra_cliente_nuevo(cliente_empleado, ps):
    iniciar(cliente_empleado, ps, cliente="Juan Díaz", telefono="8291234567")
    assert Alquiler.objects.get().cliente.nombre == "Juan Díaz"


def test_cliente_nuevo_sin_nombre_no_inicia(cliente_empleado, ps):
    r = iniciar(cliente_empleado, ps, cliente="8291234567")
    assert not Alquiler.objects.exists() and "escribe su nombre" in r.content.decode()


def test_usar_hora_gratis(cliente_empleado, ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(gratis=1)
    iniciar(cliente_empleado, ps, cliente_id=ana.pk, premio="1")
    a = Alquiler.objects.get()
    assert a.premio and a.total == 0


def test_ficha_muestra_progreso_y_hora_gratis(cliente_empleado, ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(gratis=1)
    html = cliente_empleado.get(reverse("consolas:ficha"), {"cliente_id": ana.pk, "consola": ps.pk}).content.decode()
    assert "Ana Pérez" in html and 'name="cliente_id"' in html and "Usar hora gratis" in html


def test_ficha_de_cliente_nuevo_pide_nombre(cliente_empleado, ps):
    html = cliente_empleado.get(reverse("consolas:ficha"), {"q": "Pedro Gómez", "consola": ps.pk}).content.decode()
    assert "Cliente nuevo" in html and 'name="telefono"' in html


def test_tarjeta_ocupada_muestra_cliente(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps, cliente_id=ana.pk)
    html = cliente_empleado.get(reverse("consolas:tarjetas")).content.decode()
    assert "Ana Pérez" in html


def test_terminar_dice_lo_sumado(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps, cliente_id=ana.pk)
    a = Alquiler.objects.get()
    vencer(a)
    r = cliente_empleado.post(reverse("consolas:terminar", args=[a.pk]), follow=True)
    assert "Ana Pérez: +1 h (4 de 5 h)" in r.content.decode()


def test_completar_tarjeta_avisa_hora_gratis(cliente_empleado, ps, ana):
    Cliente.objects.filter(pk=ana.pk).update(minutos=240)
    iniciar(cliente_empleado, ps, cliente_id=ana.pk)
    a = Alquiler.objects.get()
    vencer(a)
    r = cliente_empleado.post(reverse("consolas:terminar", args=[a.pk]))
    assert "evento=gratis" in r.url and f"consola={ps.pk}" in r.url  # el «+1 HORA GRATIS» sale en esa consola
    r = cliente_empleado.get(r.url)
    assert "completó su tarjeta" in r.content.decode()


def test_asignar_durante_el_juego(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps)
    a = Alquiler.objects.get()
    cliente_empleado.post(reverse("consolas:asignar", args=[a.pk]), {"cliente_id": ana.pk})
    a.refresh_from_db()
    assert a.cliente == ana


def test_terminados_hoy_sin_cliente_se_listan_y_asignan(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps)
    a = Alquiler.objects.get()
    vencer(a)
    cliente_empleado.post(reverse("consolas:terminar", args=[a.pk]))
    assert "Terminados hoy sin cliente" in cliente_empleado.get(reverse("consolas:lista")).content.decode()
    cliente_empleado.post(reverse("consolas:asignar", args=[a.pk]), {"cliente_id": ana.pk})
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
    datos = {"nombre": "Ana P.", "telefono": ana.telefono, "plan": "black", "minutos": 0, "gratis": 2, "regalo_min": 0}
    assert cliente_empleado.post(url, datos).status_code in (302, 403)
    ana.refresh_from_db()
    assert ana.plan == "club"
    client.post(url, datos)
    ana.refresh_from_db()
    assert ana.plan == "black" and ana.gratis == 2


def test_telefono_legible(ana):
    assert ana.telefono_legible == "809-555-0142"


def test_iniciar_por_nombre_de_cliente_existente(cliente_empleado, ps, ana):
    iniciar(cliente_empleado, ps, cliente="ana pérez")
    assert Alquiler.objects.get().cliente == ana


def test_cliente_nuevo_sin_telefono(cliente_empleado, ps):
    iniciar(cliente_empleado, ps, cliente="Pedro Gómez")
    iniciar(cliente_empleado, Consola.objects.create(nombre="Xbox", precio_hora=100, precio_media_hora=60), cliente="María")
    assert set(Cliente.objects.values_list("nombre", "telefono")) == {("Pedro Gómez", ""), ("María", "")}


def test_dos_clientes_con_el_mismo_nombre_piden_elegir(cliente_empleado, ps):
    Cliente.objects.create(nombre="Juan", telefono="8090000001")
    Cliente.objects.create(nombre="Juan", telefono="")
    r = iniciar(cliente_empleado, ps, cliente="Juan")
    assert not Alquiler.objects.exists() and "elige" in r.content.decode().lower()


def test_buscar_por_nombre_en_la_ficha(cliente_empleado, ps, ana):
    Cliente.objects.create(nombre="Pedro", telefono="")
    html = cliente_empleado.get(reverse("consolas:ficha"), {"q": "an", "consola": ps.pk}).content.decode()
    assert 'data-nombre="Ana Pérez"' in html and 'data-nombre="Pedro"' not in html


def test_progreso_gamer_en_clientes(cliente_empleado, ana):
    html = cliente_empleado.get(reverse("consolas:clientes")).content.decode()
    assert 'class="barra-xp' in html and "Faltan 2 h" in html


def test_clientes_se_entra_desde_consolas(cliente_empleado):
    html = cliente_empleado.get(reverse("consolas:clientes")).content.decode()
    nav = html[html.index("<nav"):html.index("</nav>")]
    assert "/consolas/clientes/" not in nav and 'href="/consolas/" aria-current="page"' in nav
    assert reverse("consolas:clientes") in cliente_empleado.get(reverse("consolas:lista")).content.decode()
