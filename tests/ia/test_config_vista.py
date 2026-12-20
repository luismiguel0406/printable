"""Documentos → IA (Gemini): solo el dueño pone la clave; nunca va a la base de datos."""
import pytest
from django.urls import reverse

from ia.models import ConfigIA


@pytest.fixture
def datos(settings, tmp_path):
    settings.DATOS_DIR = tmp_path
    return tmp_path


def test_solo_el_dueno(cliente_empleado):
    assert cliente_empleado.get(reverse("documentos_ia")).status_code in (302, 403)


def test_guardar_clave_va_a_pendiente_no_a_la_bd(client, datos):
    r = client.post(reverse("documentos_ia"), {"clave": " AIzaSyX-123 "})
    assert r.status_code == 302
    assert (datos / "gemini_pendiente.txt").read_text("utf-8") == "AIzaSyX-123"
    from django.db import connection
    with connection.cursor() as c:
        c.execute("SELECT * FROM ia_configia")
        assert "AIzaSyX-123" not in repr(c.fetchall())


def test_pagina_muestra_estado_y_privacidad(client, datos):
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": True, "modelo": "gemini-3.5-flash",
                                                      "prueba_resultado": "Conectado. Usando gemini-3.5-flash."})
    html = client.get(reverse("documentos_ia")).content.decode()
    assert "gemini-3.5-flash" in html and "Conectado" in html
    assert "aistudio.google.com" in html and "gratis" in html.lower()
    assert 'type="password"' in html


def test_probar_conexion_y_quitar(client, datos):
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": True})
    client.post(reverse("documentos_ia"), {"accion": "probar"})
    assert ConfigIA.cargar().prueba_pedida
    client.post(reverse("documentos_ia"), {"accion": "quitar"})
    assert (datos / "gemini_pendiente.txt").read_text("utf-8") == ""


def test_estado_parcial_para_refrescar(client, datos):
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": True, "prueba_pedida": True})
    html = client.get(reverse("documentos_ia"), HTTP_HX_REQUEST="true").content.decode()
    assert "Probando" in html and "every 2s" in html


def test_enlace_desde_documentos(client):
    assert reverse("documentos_ia") in client.get(reverse("documentos")).content.decode()
