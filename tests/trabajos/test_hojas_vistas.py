import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from trabajos.models import Trabajo

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def foto(nombre, color=(200, 0, 0), size=(900, 600)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG")
    return SimpleUploadedFile(nombre, b.getvalue(), content_type="image/jpeg")


def subir(c, n=5):
    r = c.post(reverse("trabajos:hojas"), {"fotos": [foto(f"f{i}.jpg") for i in range(n)]})
    assert r.status_code == 302
    return r.url


def test_imprimir_tiene_el_boton(client):
    assert reverse("trabajos:hojas") in client.get(reverse("trabajos:imprimir")).content.decode()


def test_subir_varias_fotos_abre_el_editor(client):
    url = subir(client)
    html = client.get(url).content.decode()
    assert html.count('class="foto-hoja"') == 5 and 'name="por_hoja"' in html and "Hoja completa" in html


def test_rechaza_lo_que_no_es_imagen(client):
    r = client.post(reverse("trabajos:hojas"), {"fotos": [SimpleUploadedFile("x.jpg", b"no soy una foto")]})
    assert r.status_code == 200 and "no es una imagen" in r.content.decode()


def test_vista_previa_de_una_hoja(client):
    url = subir(client)
    lote = url.rstrip("/").split("/")[-1]
    r = client.get(reverse("trabajos:hojas_vista", args=[lote, 1]), {"por_hoja": 4, "modo": "llenar", "orden": "4,3,2,1,0", "aparte": "0"})
    assert r["Content-Type"] == "image/jpeg"
    assert Image.open(io.BytesIO(r.content)).width > Image.open(io.BytesIO(r.content)).height


def test_enviar_a_imprimir_crea_el_trabajo(client):
    url = subir(client, 5)
    lote = url.rstrip("/").split("/")[-1]
    r = client.post(reverse("trabajos:hojas_enviar", args=[lote]), {"por_hoja": 4, "modo": "llenar", "orden": "0,1,2,3,4", "aparte": "4"})
    t = Trabajo.objects.get()
    assert r.status_code == 302 and r.url.endswith(f"?trabajo={t.pk}")
    assert t.total_paginas == 2 and t.nombre_original.startswith("5 imágenes")


def test_lote_invalido(client):
    assert client.get(reverse("trabajos:hojas_editar", args=["..etc"])).status_code == 404
    assert client.get("/hojas/%2e%2e%2fetc/").status_code == 404


def test_quitar_desde_varias_imagenes_borra_las_fotos_y_vuelve_a_imprimir(client, settings):
    url = subir(client, 3)
    lote = url.rstrip("/").split("/")[-1]
    html = client.get(url).content.decode()
    assert reverse("trabajos:hojas_quitar", args=[lote]) in html and "Quitar" in html
    r = client.post(reverse("trabajos:hojas_quitar", args=[lote]))
    assert r.status_code == 302 and r.url == reverse("trabajos:imprimir")
    assert not (settings.MEDIA_ROOT / "hojas" / lote).exists()
    assert client.get(url).status_code == 404
