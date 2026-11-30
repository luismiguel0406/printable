from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from consolas.models import Alquiler, Consola
from papeleria.models import Venta
from trabajos.models import VentaCopia
from trabajos.resumen import resumen_por_dia

pytestmark = pytest.mark.django_db


def a_las(d: date, hora=10):
    return timezone.make_aware(datetime(d.year, d.month, d.day, hora))


@pytest.fixture
def ventas():
    hoy = timezone.localdate()
    ayer = hoy - timedelta(days=1)
    v = Venta.objects.create(total=Decimal("75"))
    Venta.objects.filter(pk=v.pk).update(fecha=a_las(ayer))
    anulada = Venta.objects.create(total=Decimal("500"), anulada=True)
    Venta.objects.filter(pk=anulada.pk).update(fecha=a_las(ayer))
    c = VentaCopia.objects.create(tipo="bn", cantidad=4, precio_unitario=5, total=Decimal("20"))
    VentaCopia.objects.filter(pk=c.pk).update(fecha=a_las(ayer, 23))  # 11 p. m. hora local: sigue siendo ayer
    ps = Consola.objects.create(nombre="PS", precio_hora=100, precio_media_hora=60)
    Alquiler.objects.create(consola=ps, inicio=a_las(hoy, 9), fin=a_las(hoy, 10), minutos=60, total=Decimal("100"), estado="terminado")
    Alquiler.objects.create(consola=ps, inicio=a_las(ayer, 9), fin=a_las(ayer, 10), minutos=60, total=Decimal("100"), estado="cancelado")
    return hoy, ayer


def test_resumen_por_dia_agrupa_y_excluye_anulados(ventas):
    hoy, ayer = ventas
    dias = dict(resumen_por_dia(ayer, hoy))
    assert dias[ayer].papeleria == Decimal("75") and dias[ayer].copias == Decimal("20") and dias[ayer].consolas == 0
    assert dias[ayer].total == Decimal("95") and dias[hoy].total == Decimal("100")


def test_dias_sin_ventas_no_aparecen(ventas):
    hoy, ayer = ventas
    assert [d for d, _ in resumen_por_dia(hoy - timedelta(days=10), hoy)] == [hoy, ayer]


def test_pantalla_por_dia_con_total_del_periodo(client, ventas):
    hoy, ayer = ventas
    html = client.get(reverse("trabajos:por_dia")).content.decode()
    assert ayer.strftime("%d/%m/%Y") in html and "RD$ 95.00" in html and "RD$ 195.00" in html


def test_elegir_mes(client, ventas):
    hoy, _ = ventas
    otro = (hoy.replace(day=1) - timedelta(days=40))
    html = client.get(reverse("trabajos:por_dia"), {"mes": otro.strftime("%Y-%m")}).content.decode()
    assert "No hubo ventas" in html


def test_empleado_no_ve_caja_por_dia(cliente_empleado):
    assert cliente_empleado.get(reverse("trabajos:por_dia")).status_code == 403
    assert reverse("trabajos:por_dia") not in cliente_empleado.get(reverse("trabajos:historial")).content.decode()
