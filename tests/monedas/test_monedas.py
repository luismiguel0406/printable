from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from monedas.models import Paquete, VentaMoneda


@pytest.fixture
def ff310(db):
    return Paquete.objects.create(juego="freefire", nombre="310 diamantes", precio=Decimal("225"), costo=Decimal("180"))


@pytest.fixture
def rb800(db):
    return Paquete.objects.create(juego="roblox", nombre="800 Robux", precio=Decimal("650"), costo=Decimal("580"))


def registrar(cliente, paquete, jugador="551203877", costo=None, **extra):
    datos = {"paquete": paquete.pk, "jugador": jugador, "costo": paquete.costo if costo is None else costo, **extra}
    return cliente.post(reverse("monedas:vender"), datos)


# --- Task 1: modelos --------------------------------------------------------
def test_ganancia_es_total_menos_costo(db):
    v = VentaMoneda(total=Decimal("500"), costo=Decimal("250"))
    assert v.ganancia == Decimal("250")


def test_nombre_unico_por_juego(ff310):
    with pytest.raises(IntegrityError), transaction.atomic():
        Paquete.objects.create(juego="freefire", nombre="310 Diamantes", precio=1, costo=1)
    Paquete.objects.create(juego="roblox", nombre="310 diamantes", precio=1, costo=1)


# --- Task 2: vender ---------------------------------------------------------
def test_registrar_venta_copia_precio_y_costo_del_dia(cliente_empleado, ff310):
    r = registrar(cliente_empleado, ff310, costo="90", referencia="9AB12345CD6789012")
    assert r.status_code == 302
    v = VentaMoneda.objects.get()
    assert (v.juego, v.nombre, v.total, v.costo, v.ganancia) == ("freefire", "310 diamantes", Decimal("225"), Decimal("90"), Decimal("135"))
    assert v.jugador == "551203877" and v.referencia == "9AB12345CD6789012" and v.usuario.username == "caja"


def test_post_ignora_precio_mandado(cliente_empleado, rb800):
    registrar(cliente_empleado, rb800, jugador="@mateo_rd", precio="1", total="1")
    assert VentaMoneda.objects.get().total == Decimal("650")


def test_paquete_inactivo_rechazado(cliente_empleado, ff310):
    ff310.activo = False
    ff310.save()
    r = registrar(cliente_empleado, ff310)
    assert r.status_code == 200 and not VentaMoneda.objects.exists()


def test_jugador_obligatorio(cliente_empleado, ff310):
    r = registrar(cliente_empleado, ff310, jugador="   ")
    assert r.status_code == 200 and "ID o usuario" in r.content.decode() and not VentaMoneda.objects.exists()


@pytest.mark.parametrize("costo", ["", "-5", "abc", "1000000"])
def test_costo_invalido(cliente_empleado, ff310, costo):
    r = registrar(cliente_empleado, ff310, costo=costo)
    assert r.status_code == 200 and not VentaMoneda.objects.exists()


def test_solo_dueno_anula(client, cliente_empleado, ff310):
    registrar(cliente_empleado, ff310)
    v = VentaMoneda.objects.get()
    assert cliente_empleado.post(reverse("monedas:anular", args=[v.pk])).status_code == 403
    client.post(reverse("monedas:anular", args=[v.pk]))
    v.refresh_from_db()
    assert v.anulada


def test_pantalla_muestra_paquetes_y_ventas_de_hoy(cliente_empleado, ff310, rb800):
    registrar(cliente_empleado, ff310, costo="100")
    html = cliente_empleado.get(reverse("monedas:vender")).content.decode()
    assert "310 diamantes" in html and "800 Robux" in html and "551203877" in html
    assert 'type="password"' not in html


def test_buscar_por_jugador_todas_las_fechas(cliente_empleado, ff310):
    registrar(cliente_empleado, ff310, jugador="777000111")
    VentaMoneda.objects.update(fecha=timezone.now() - timedelta(days=40))
    registrar(cliente_empleado, ff310, jugador="222")
    html = cliente_empleado.get(reverse("monedas:vender"), {"q": "777"}).content.decode()
    assert "777000111" in html


def test_buscar_escapa_html(cliente_empleado, ff310):
    registrar(cliente_empleado, ff310, jugador="<script>x</script>")
    html = cliente_empleado.get(reverse("monedas:vender"), {"q": "<script>"}).content.decode()
    assert "<script>x</script>" not in html and "&lt;script&gt;x" in html


def test_menu_muestra_monedas(cliente_empleado, db):
    html = cliente_empleado.get(reverse("monedas:vender")).content.decode()
    assert 'href="/monedas/"' in html


# --- Task 3: paquetes -------------------------------------------------------
def test_empleado_no_entra_a_paquetes(cliente_empleado, ff310):
    assert cliente_empleado.get(reverse("monedas:paquetes")).status_code == 403
    assert cliente_empleado.post(reverse("monedas:paquete_editar", args=[ff310.pk]),
                                 {"juego": "freefire", "nombre": "x", "precio": "1", "costo": "1"}).status_code == 403


def test_dueno_crea_y_edita_paquete(client, db):
    client.post(reverse("monedas:paquetes"), {"juego": "roblox", "nombre": "400 Robux", "precio": "350", "costo": "290"})
    p = Paquete.objects.get(nombre="400 Robux")
    client.post(reverse("monedas:paquete_editar", args=[p.pk]), {"juego": "roblox", "nombre": "400 Robux", "precio": "360", "costo": "295"})
    p.refresh_from_db()
    assert (p.precio, p.costo) == (Decimal("360"), Decimal("295"))


def test_ocultar_paquete_lo_quita_de_vender(client, ff310):
    client.post(reverse("monedas:paquete_activo", args=[ff310.pk]))
    assert "310 diamantes" not in client.get(reverse("monedas:vender")).content.decode()
