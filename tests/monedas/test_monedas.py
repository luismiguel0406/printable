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


def registrar(cliente, paquete, jugador="551203877", **extra):
    datos = {"paquete": paquete.pk, "jugador": jugador, **extra}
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
def test_registrar_venta_copia_precio_y_costo_del_paquete(cliente_empleado, ff310):
    r = registrar(cliente_empleado, ff310, referencia="9AB12345CD6789012")
    assert r.status_code == 302
    v = VentaMoneda.objects.get()
    assert (v.juego, v.nombre, v.total, v.costo, v.ganancia) == ("freefire", "310 diamantes", Decimal("225"), Decimal("180"), Decimal("45"))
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


@pytest.mark.parametrize("quien", ["cliente_empleado", "client"])
def test_nadie_cambia_el_costo_al_vender(request, ff310, quien):
    registrar(request.getfixturevalue(quien), ff310, costo="1")
    assert VentaMoneda.objects.get().costo == Decimal("180")


def test_pantalla_no_deja_escribir_el_costo(cliente_empleado, ff310):
    html = cliente_empleado.get(reverse("monedas:vender")).content.decode()
    assert 'name="costo"' not in html


def test_solo_dueno_anula(client, cliente_empleado, ff310):
    registrar(cliente_empleado, ff310)
    v = VentaMoneda.objects.get()
    assert cliente_empleado.post(reverse("monedas:anular", args=[v.pk])).status_code == 403
    client.post(reverse("monedas:anular", args=[v.pk]))
    v.refresh_from_db()
    assert v.anulada


def test_pantalla_muestra_paquetes_y_ventas_de_hoy(cliente_empleado, ff310, rb800):
    registrar(cliente_empleado, ff310)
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


# --- Costos y ganancias solo en el historial ---------------------------------
@pytest.mark.parametrize("quien", ["cliente_empleado", "client"])
def test_pantalla_de_venta_no_muestra_costo_ni_ganancia(request, ff310, quien):
    c = request.getfixturevalue(quien)
    r = registrar(c, ff310)
    html = c.get(reverse("monedas:vender")).content.decode()
    assert "225.00" in html and "551203877" in html
    assert "Ganancia" not in html and "ganancia" not in html and "180.00" not in html and "Costo" not in html
    from django.contrib.messages import get_messages
    assert all("ganancia" not in str(m) for m in get_messages(r.wsgi_request))


def test_historial_muestra_recargas_con_costo_y_ganancia_al_dueno(client, cliente_empleado, ff310):
    registrar(cliente_empleado, ff310, referencia="9AB1")
    html = client.get(reverse("trabajos:historial")).content.decode()
    assert "Monedas de juegos" in html and "551203877" in html and "180.00" in html and "45.00" in html


def test_historial_empleado_no_ve_costos_de_monedas(cliente_empleado, ff310):
    registrar(cliente_empleado, ff310)
    html = cliente_empleado.get(reverse("trabajos:historial")).content.decode()
    assert "180.00" not in html


def test_tarjetas_con_icono_segun_el_juego(cliente_empleado, ff310, rb800):
    html = cliente_empleado.get(reverse("monedas:vender")).content.decode()
    ff = html[html.index(f'name="paquete" value="{ff310.pk}"'):html.index("</label>", html.index(f'name="paquete" value="{ff310.pk}"'))]
    rb = html[html.index(f'name="paquete" value="{rb800.pk}"'):html.index("</label>", html.index(f'name="paquete" value="{rb800.pk}"'))]
    assert 'class="icono-moneda diamante"' in ff and "robux" not in ff
    assert 'class="icono-moneda robux"' in rb and "diamante" not in rb
