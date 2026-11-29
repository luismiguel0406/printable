import pytest
from django.urls import reverse

from trabajos.models import Trabajo

pytestmark = pytest.mark.django_db


@pytest.fixture
def dueno(admin_user):
    return admin_user  # con un superusuario creado, el primer uso ya pasó


@pytest.mark.parametrize("ruta", ["/", "/historial/", "/copias/", "/papeleria/", "/consolas/", "/perfiles/",
                                  "/tarifas/", "/auditoria/", "/impresoras/"])
def test_sin_sesion_todo_pide_entrar(cliente_anonimo, dueno, ruta):
    r = cliente_anonimo.get(ruta)
    assert r.status_code == 302 and r.url.startswith("/entrar/")


def test_sin_sesion_no_se_puede_subir_ni_imprimir(cliente_anonimo, dueno, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    archivo = SimpleUploadedFile("a.png", b"\x89PNG\r\n\x1a\n", content_type="image/png")
    r = cliente_anonimo.post("/", {"archivo": archivo})
    assert r.status_code == 302 and r.url.startswith("/entrar/") and Trabajo.objects.count() == 0


def test_entrar_y_estaticos_sin_sesion(cliente_anonimo, dueno):
    assert cliente_anonimo.get("/entrar/").status_code == 200
    assert cliente_anonimo.get("/favicon.ico").status_code in (301, 302)


def test_empleado_no_entra_a_impresoras(cliente_empleado):
    assert cliente_empleado.get(reverse("impresora:lista")).status_code == 403
    assert cliente_empleado.post(reverse("impresora:buscar")).status_code == 403
    html = cliente_empleado.get("/").content.decode()
    assert 'href="/impresoras/"' not in html


def test_dueno_ve_impresoras(client):
    assert client.get(reverse("impresora:lista")).status_code == 200
    assert 'href="/impresoras/"' in client.get("/").content.decode()
