import pytest
from django.urls import reverse

from escaner.models import Escaneo
from papeleria.models import Venta

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def datos(settings, tmp_path):
    settings.CARPETA_ESCANEOS = tmp_path / "escaneos"
    settings.MEDIA_ROOT = tmp_path / "media"


def escanear(c, color="1", calidad="200"):
    return c.post(reverse("escaner:escanear"), {"dispositivo": "falso", "color": color, "calidad": calidad})


def test_pantalla_lista_el_escaner(cliente_empleado):
    html = cliente_empleado.get(reverse("escaner:pantalla")).content.decode()
    assert "EPSON L355 Series (escáner de prueba)" in html and "Escanear página" in html


def test_escanear_dos_paginas_y_cobrar(cliente_empleado):
    escanear(cliente_empleado); escanear(cliente_empleado, color="0")
    e = Escaneo.objects.get()
    assert e.hojas.count() == 2 and e.estado == "borrador"
    html = cliente_empleado.get(reverse("escaner:pantalla")).content.decode()
    assert "RD$ 50.00" in html and html.count('class="hoja-escaneada"') == 2
    r = cliente_empleado.post(reverse("escaner:cobrar", args=[e.pk]), {"formato": "pdf"})
    e.refresh_from_db()
    assert r.status_code == 302 and e.estado == "cobrado" and Venta.objects.get().total == 50
    html = cliente_empleado.get(r.url).content.decode()
    assert "Abrir carpeta" in html and reverse("escaner:descargar", args=[e.pk]) in html


def test_quitar_pagina_renumera(cliente_empleado):
    escanear(cliente_empleado); escanear(cliente_empleado); escanear(cliente_empleado)
    e = Escaneo.objects.get()
    cliente_empleado.post(reverse("escaner:quitar", args=[e.hojas.get(numero=2).pk]))
    assert list(e.hojas.values_list("numero", flat=True)) == [1, 2]


def test_descargar_el_archivo(cliente_empleado):
    escanear(cliente_empleado)
    e = Escaneo.objects.get()
    cliente_empleado.post(reverse("escaner:cobrar", args=[e.pk]), {"formato": "jpg"})
    r = cliente_empleado.get(reverse("escaner:descargar", args=[e.pk]))
    assert r.status_code == 200 and "attachment" in r["Content-Disposition"] and ".jpg" in r["Content-Disposition"]


def test_descartar(cliente_empleado):
    escanear(cliente_empleado)
    e = Escaneo.objects.get()
    cliente_empleado.post(reverse("escaner:descartar", args=[e.pk]))
    e.refresh_from_db()
    assert e.estado == "descartado" and Venta.objects.count() == 0


def test_sin_articulo_avisa(cliente_empleado):
    from papeleria.models import Articulo

    Articulo.objects.filter(nombre="Escaneo").update(activo=False)
    escanear(cliente_empleado)
    e = Escaneo.objects.get()
    r = cliente_empleado.post(reverse("escaner:cobrar", args=[e.pk]), {"formato": "pdf"}, follow=True)
    assert "Agrega el artículo «Escaneo»" in r.content.decode()


def test_menu_tiene_escanear(cliente_empleado):
    html = cliente_empleado.get("/").content.decode()
    assert 'href="/escanear/"' in html
