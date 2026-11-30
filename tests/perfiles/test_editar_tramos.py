from decimal import Decimal

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def datos(perfil, tipo, filas, extra=None):
    """filas: lista de (tramo|None, nombre, hasta, precio, borrar)."""
    d = {f"{tipo}-TOTAL_FORMS": str(len(filas)), f"{tipo}-INITIAL_FORMS": str(sum(1 for f in filas if f[0])),
         f"{tipo}-MIN_NUM_FORMS": "0", f"{tipo}-MAX_NUM_FORMS": "1000", "tabla": tipo}
    for i, (t, nombre, hasta, precio, borrar) in enumerate(filas):
        d.update({f"{tipo}-{i}-id": str(t.pk) if t else "", f"{tipo}-{i}-perfil": str(perfil.pk),
                  f"{tipo}-{i}-nombre": nombre, f"{tipo}-{i}-hasta": str(hasta), f"{tipo}-{i}-precio": str(precio)})
        if borrar:
            d[f"{tipo}-{i}-DELETE"] = "on"
    return d


def filas_actuales(perfil, tipo):
    return [(t, t.nombre, t.hasta, t.precio, False) for t in perfil.tramos.filter(tipo=tipo)]


def test_editar_perfil_muestra_las_dos_tablas(client, perfil):
    html = client.get(reverse("perfiles:editar", args=[perfil.pk])).content.decode()
    assert 'id="precios"' in html and "Medio color" in html and "Texto B/N" in html


def test_perfil_bn_solo_muestra_tabla_negro(client, perfil_bn_carta):
    html = client.get(reverse("perfiles:editar", args=[perfil_bn_carta.pk])).content.decode()
    assert "Texto B/N" in html and "Medio color" not in html


def test_dueno_cambia_borra_y_agrega_tramos(client, perfil):
    filas = filas_actuales(perfil, "color")
    filas[3] = (filas[3][0], "Completo", 100, "90", False)
    filas[0] = (filas[0][0], "Varias imágenes", 25, "35", True)
    filas.append((None, "Casi nada", 5, "15", False))
    r = client.post(reverse("perfiles:tramos", args=[perfil.pk]), datos(perfil, "color", filas))
    assert r.status_code == 302
    color = {t.nombre: (t.hasta, t.precio) for t in perfil.tramos.filter(tipo="color")}
    assert color == {"Casi nada": (5, Decimal("15")), "Medio color": (50, Decimal("45")),
                     "Semi completo": (80, Decimal("60")), "Completo": (100, Decimal("90"))}
    assert perfil.tramos.filter(tipo="negro").count() == 4


def test_hasta_repetido_da_error(client, perfil):
    filas = filas_actuales(perfil, "negro") + [(None, "Otro", 50, "30", False)]
    r = client.post(reverse("perfiles:tramos", args=[perfil.pk]), datos(perfil, "negro", filas))
    assert r.status_code == 200 and "Dos tramos no pueden tener el mismo" in r.content.decode()
    assert perfil.tramos.filter(tipo="negro").count() == 4


def test_hasta_fuera_de_rango_da_error(client, perfil):
    filas = filas_actuales(perfil, "negro")
    filas[3] = (filas[3][0], "Pleno", 120, "40", False)
    r = client.post(reverse("perfiles:tramos", args=[perfil.pk]), datos(perfil, "negro", filas))
    assert r.status_code == 200 and perfil.tramos.get(nombre="Pleno B/N").hasta == 100


def test_empleado_no_puede_editar_tramos(cliente_empleado, perfil):
    r = cliente_empleado.post(reverse("perfiles:tramos", args=[perfil.pk]),
                              datos(perfil, "negro", filas_actuales(perfil, "negro")))
    assert r.status_code == 403


def test_tablas_de_precios_separadas(client, perfil):
    html = client.get(reverse("perfiles:editar", args=[perfil.pk])).content.decode()
    assert html.count('class="tarjeta tabla-precios"') == 2
