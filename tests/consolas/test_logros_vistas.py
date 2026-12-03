from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from consolas.models import Alquiler, Cliente, Consola, Logro

pytestmark = pytest.mark.django_db


@pytest.fixture
def ps():
    return Consola.objects.create(nombre="PS5", precio_hora=Decimal("100"), precio_media_hora=Decimal("60"))


@pytest.fixture
def juan():
    return Cliente.objects.create(nombre="Juan Díaz", telefono="8295550123")


def test_cliente_nuevo_con_quien_lo_trajo(cliente_empleado, ps, juan):
    cliente_empleado.post(reverse("consolas:iniciar", args=[ps.pk]), {"minutos": 60, "cliente": "Pedro", "trajo": "juan díaz"})
    assert Cliente.objects.get(nombre="Pedro").referido_por == juan


def test_ficha_de_cliente_nuevo_pregunta_quien_lo_trajo(cliente_empleado, ps, juan):
    html = cliente_empleado.get(reverse("consolas:ficha"), {"q": "Pedro"}).content.decode()
    assert 'name="trajo"' in html and "Juan Díaz" in html


def test_usar_30_min_gratis(cliente_empleado, ps, juan):
    Cliente.objects.filter(pk=juan.pk).update(regalo_min=30)
    html = cliente_empleado.get(reverse("consolas:ficha"), {"cliente_id": juan.pk}).content.decode()
    assert "Usar 30 min gratis" in html
    cliente_empleado.post(reverse("consolas:iniciar", args=[ps.pk]), {"cliente_id": juan.pk, "regalo": "1"})
    a = Alquiler.objects.get()
    assert a.minutos == 30 and a.total == 0


def test_terminar_celebra_logros(cliente_empleado, ps, juan):
    cliente_empleado.post(reverse("consolas:iniciar", args=[ps.pk]), {"minutos": 60, "cliente_id": juan.pk})
    a = Alquiler.objects.get()
    inicio = timezone.now() - timedelta(minutes=61)
    Alquiler.objects.filter(pk=a.pk).update(inicio=inicio, fin=inicio + timedelta(minutes=60))
    cliente_empleado.post(reverse("consolas:terminar", args=[a.pk]))
    html = cliente_empleado.get(reverse("consolas:lista")).content.decode()
    assert 'id="logros-nuevos"' in html and "Bienvenida" in html
    assert 'id="logros-nuevos"' not in cliente_empleado.get(reverse("consolas:lista")).content.decode()  # una sola vez


def test_ficha_del_cliente_con_vitrina(cliente_empleado, juan):
    Logro.objects.create(cliente=juan, codigo="bienvenida", fecha=timezone.now())
    html = cliente_empleado.get(reverse("consolas:cliente", args=[juan.pk])).content.decode()
    assert "Bienvenida" in html and "logro bloqueado" in html and "Recluta" in html
    assert reverse("consolas:cliente_editar", args=[juan.pk]) not in html


def test_racha_en_la_consola(cliente_empleado, ps, juan):
    hace = timezone.now() - timedelta(days=7)
    Alquiler.objects.create(consola=ps, cliente=juan, inicio=hace, fin=hace, minutos=60, total=100,
                            estado="terminado", terminado_en=hace, acreditado=60)
    cliente_empleado.post(reverse("consolas:iniciar", args=[ps.pk]), {"minutos": 60, "cliente_id": juan.pk})
    html = cliente_empleado.get(reverse("consolas:tarjetas")).content.decode()
    assert 'class="racha' in html
