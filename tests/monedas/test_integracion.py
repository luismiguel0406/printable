"""Las recargas entran a Hoy en caja, Ventas por día, el correo del cuadre y el gráfico."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from monedas.models import VentaMoneda

pytestmark = pytest.mark.django_db


def recarga(dia, total, costo, anulada=False):
    v = VentaMoneda.objects.create(juego="freefire", nombre="310 diamantes", total=total, costo=costo,
                                   jugador="551", anulada=anulada)
    VentaMoneda.objects.filter(pk=v.pk).update(fecha=timezone.make_aware(datetime.combine(dia, time(15))))


def test_resumen_del_dia_suma_monedas_sin_anuladas():
    from trabajos.resumen import resumen_del_dia
    hoy = timezone.localdate()
    recarga(hoy, Decimal("500"), Decimal("250"))
    recarga(hoy, Decimal("225"), Decimal("180"), anulada=True)
    r = resumen_del_dia()
    assert r.monedas == Decimal("500") and r.total == Decimal("500")


def test_resumen_por_dia_incluye_monedas(client):
    from trabajos.resumen import resumen_por_dia
    ayer = timezone.localdate() - timedelta(days=1)
    recarga(ayer, Decimal("650"), Decimal("580"))
    dias = dict(resumen_por_dia(ayer, ayer))
    assert dias[ayer].monedas == Decimal("650")
    html = client.get(reverse("trabajos:por_dia")).content.decode()
    assert "Monedas" in html and "650.00" in html


def test_hoy_en_caja_muestra_monedas(client):
    recarga(timezone.localdate(), Decimal("375"), Decimal("300"))
    html = client.get(reverse("papeleria:vender")).content.decode()
    assert "Monedas" in html and "375.00" in html


def test_correo_tiene_monedas_y_ganancia():
    from cuadre import correo
    dia = date(2026, 12, 12)
    recarga(dia, Decimal("500"), Decimal("250"))
    recarga(dia, Decimal("225"), Decimal("180"))
    recarga(dia, Decimal("100"), Decimal("50"), anulada=True)
    d = correo.armar(dia)
    assert d["categorias"]["Monedas de juegos"] == Decimal("725") and d["total"] == Decimal("725")
    assert d["ganancia_monedas"] == Decimal("295")
    assert d["ventas_anuladas"] == 1
    asunto, texto, html = correo.componer(d)
    assert "Monedas de juegos: RD$ 725.00" in texto and "Ganancia en monedas: RD$ 295.00" in texto
    assert "Ganancia en monedas" in html


def test_correo_sin_monedas_no_muestra_ganancia():
    from cuadre import correo
    asunto, texto, html = correo.componer(correo.armar(date(2026, 12, 12)))
    assert "Ganancia en monedas" not in texto and "Ganancia en monedas" not in html


def test_grafico_tiene_serie_monedas():
    from cuadre.grafico import series
    hoy = date(2026, 12, 12)
    recarga(hoy, Decimal("300"), Decimal("200"))
    d = series(hoy, 30)
    assert d["series"]["Monedas de juegos"][-1] == 300 and d["series"]["Total"][-1] == 300
