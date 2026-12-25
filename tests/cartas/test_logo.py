"""Logo opcional de la empresa, encima o debajo del nombre, en las cartas con membrete."""
import io

import docx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from cartas import almacen, render, tipos
from tests.almacenes import unica_carta

from .test_views import POST

pytestmark = pytest.mark.django_db


def imagen(color="red", formato="PNG", tam=(600, 200)):
    b = io.BytesIO(); Image.new("RGB", tam, color).save(b, formato)
    return SimpleUploadedFile(f"logo.{formato.lower()}", b.getvalue(), f"image/{formato.lower()}")


def test_solo_las_cartas_con_membrete_tienen_logo(cliente_empleado):
    for tipo, tiene in (("trabajo", True), ("recomendacion", True), ("no_objecion", True),
                        ("renuncia", False), ("vacaciones", False), ("poder", False)):
        html = cliente_empleado.get(reverse("cartas:nueva") + f"?tipo={tipo}").content.decode()
        assert ('name="logo"' in html) is tiene, tipo
        assert ('enctype="multipart/form-data"' in html)


@pytest.mark.parametrize("posicion,orden", [("encima", ["logo", "empresa"]), ("debajo", ["empresa", "logo"])])
def test_bloques_con_logo_encima_o_debajo(tmp_path, posicion, orden):
    logo = tmp_path / "logo.png"; Image.new("RGB", (10, 10)).save(logo)
    d = tipos.limpiar("trabajo", {**POST, "logo_posicion": posicion})
    b = tipos.bloques("trabajo", d, logo=logo)
    primeros = ["logo" if x.imagen else "empresa" for x in b[:2]]
    assert primeros == orden
    assert not any(x.imagen for x in tipos.bloques("trabajo", d))   # sin logo, nada cambia


def test_guardar_con_logo_y_se_ve_en_la_vista_el_pdf_y_el_word(cliente_empleado, tmp_path):
    cliente_empleado.post(reverse("cartas:nueva"), {**POST, "accion": "guardar", "logo": imagen(), "logo_posicion": "debajo"})
    c = unica_carta()
    assert (c.carpeta / "logo.png").exists() and c.datos["logo_posicion"] == "debajo"
    with Image.open(c.carpeta / "logo.png") as im:
        assert max(im.size) <= 1200
    html = cliente_empleado.get(reverse("cartas:editar", args=[c.pk])).content.decode()
    assert reverse("cartas:logo", args=[c.pk]) in html and "Quitar logo" in html
    assert cliente_empleado.get(reverse("cartas:logo", args=[c.pk]))["Content-Type"] == "image/png"
    vista = cliente_empleado.post(reverse("cartas:vista"), {**POST, "logo_url": reverse("cartas:logo", args=[c.pk])}).content.decode()
    assert f'src="{reverse("cartas:logo", args=[c.pk])}"' in vista
    pdf_html = render.html(tipos.bloques("trabajo", c.datos, logo=c.carpeta / "logo.png"), para_pdf=True)
    assert 'src="file:' in pdf_html
    ruta = render.word(tipos.bloques("trabajo", c.datos, logo=c.carpeta / "logo.png"), tmp_path / "c.docx")
    assert len(docx.Document(ruta).inline_shapes) == 1


def test_la_vista_previa_no_acepta_cualquier_direccion(cliente_empleado):
    vista = cliente_empleado.post(reverse("cartas:vista"), {**POST, "logo_url": "https://otro.sitio/x.png"}).content.decode()
    assert "otro.sitio" not in vista


def test_quitar_logo(cliente_empleado):
    cliente_empleado.post(reverse("cartas:nueva"), {**POST, "accion": "guardar", "logo": imagen()})
    c = unica_carta()
    cliente_empleado.post(reverse("cartas:editar", args=[c.pk]), {**POST, "quitar_logo": "on"})
    assert not (c.carpeta / "logo.png").exists()


def test_archivo_que_no_es_imagen(cliente_empleado):
    r = cliente_empleado.post(reverse("cartas:nueva"), {**POST, "accion": "guardar",
                                                        "logo": SimpleUploadedFile("x.png", b"no soy imagen", "image/png")}, follow=True)
    assert "no es una imagen" in r.content.decode()
    assert not (unica_carta().carpeta / "logo.png").exists()


def test_la_empresa_recuerda_su_logo(cliente_empleado):
    cliente_empleado.post(reverse("cartas:nueva"), {**POST, "accion": "guardar", "logo": imagen("blue")})
    r = cliente_empleado.get(reverse("cartas:empresa"), {"nombre": "comercial ejemplo"}).json()
    assert r["logo"].startswith(reverse("cartas:logo_empresa"))
    assert cliente_empleado.get(r["logo"])["Content-Type"] == "image/png"
    # otra carta de la misma empresa, sin subir logo: se pone el de la empresa
    cliente_empleado.post(reverse("cartas:nueva"), {**POST, "accion": "guardar", "nombre": "Ana Pérez", "genero": "F",
                                                    "logo_empresa": "on"})
    ana = next(c for c in almacen.todas() if c.persona == "Ana Pérez")
    assert (ana.carpeta / "logo.png").exists()


def test_cambiar_el_logo_otro_dia_es_un_cambio(cliente_empleado):
    from cartas import cobro
    cliente_empleado.post(reverse("cartas:nueva"), {**POST, "accion": "guardar"})
    c = unica_carta()
    antes = cobro.huella(c)
    cliente_empleado.post(reverse("cartas:editar", args=[c.pk]), {**POST, "logo": imagen()})
    c.refresh_from_db()
    assert cobro.huella(c) != antes
