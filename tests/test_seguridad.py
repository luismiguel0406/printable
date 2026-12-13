"""Arreglos de la revisión de seguridad (docs/seguridad.md)."""
import sys
import types
from datetime import timedelta
from pathlib import Path

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from trabajos.models import Trabajo

pytestmark = pytest.mark.django_db


# --- #1: Word sin macros -------------------------------------------------------------------
def test_word_abre_con_macros_desactivadas(monkeypatch):
    orden = []

    class Doc:
        def SaveAs2(self, salida, FileFormat):
            orden.append("guardar")

        def Close(self, guardar):
            pass

    class Documentos:
        def Open(self, ruta, **kw):
            orden.append(("abrir", kw))
            return Doc()

    class Word:
        Documents = Documentos()

        def __setattr__(self, nombre, valor):
            orden.append((nombre, valor))

        def Quit(self):
            pass

    cliente = types.SimpleNamespace(DispatchEx=lambda nombre: Word())
    monkeypatch.setitem(sys.modules, "win32com", types.SimpleNamespace(client=cliente))
    monkeypatch.setitem(sys.modules, "win32com.client", cliente)
    monkeypatch.setitem(sys.modules, "pythoncom", types.SimpleNamespace(CoInitialize=lambda: None, CoUninitialize=lambda: None))
    from trabajos import word_a_pdf

    word_a_pdf.convertir("a.doc", "a.pdf")
    i_seg = orden.index(("AutomationSecurity", 3))
    i_abrir = next(i for i, o in enumerate(orden) if isinstance(o, tuple) and o[0] == "abrir")
    assert i_seg < i_abrir
    kw = orden[i_abrir][1]
    assert kw["ReadOnly"] and kw["ConfirmConversions"] is False and kw["OpenAndRepair"] is False


# --- #2: número de trabajo de Windows ------------------------------------------------------
def test_auditoria_marca_impresion_con_nombre_copiado():
    from auditoria import servicios
    from auditoria.eventos import EventoImpresion

    t = Trabajo.objects.create(nombre_original="a", enviado_en=timezone.now(), id_cola=12, impresora_cola="EPSON L355 Series")
    real = EventoImpresion(1, timezone.now(), f"Printable#{t.pk} a", "Caja", "EPSON L355 Series", 1, id_cola=12)
    copia = EventoImpresion(2, timezone.now(), f"Printable#{t.pk} otro.docx", "Caja", "EPSON L355 Series", 3, id_cola=13)
    nuevas = servicios.registrar_eventos([real, copia])
    assert [f.documento for f in nuevas] == [f"Printable#{t.pk} otro.docx"]


# --- #4: sesiones ----------------------------------------------------------------------------
def test_sesion_se_cierra_al_cerrar_el_navegador(settings):
    assert settings.SESSION_EXPIRE_AT_BROWSER_CLOSE is True


def test_dueno_inactivo_15_minutos_debe_entrar_de_nuevo(client):
    assert client.get("/historial/").status_code == 200
    s = client.session
    s["ultima_actividad"] = (timezone.now() - timedelta(minutes=16)).timestamp()
    s.save()
    r = client.get("/historial/")
    assert r.status_code == 302 and r.url.startswith("/entrar/")


def test_empleado_no_se_cierra_a_los_15_minutos(cliente_empleado):
    cliente_empleado.get("/")
    s = cliente_empleado.session
    s["ultima_actividad"] = (timezone.now() - timedelta(minutes=30)).timestamp()
    s.save()
    assert cliente_empleado.get("/").status_code == 200


# --- #5: intentos de entrada -----------------------------------------------------------------
@pytest.fixture
def anonimo(cliente_anonimo, django_user_model):
    cache.clear()
    django_user_model.objects.create_superuser("dueno", "", "clave-buena-123")
    yield cliente_anonimo
    cache.clear()


def entrar(c, clave):
    return c.post(reverse("entrar"), {"username": "dueno", "password": clave})


def test_cinco_fallos_bloquean_aunque_luego_acierte(anonimo):
    for _ in range(5):
        assert entrar(anonimo, "mala").status_code == 200
    r = entrar(anonimo, "clave-buena-123")
    assert r.status_code == 200 and "Demasiados intentos" in r.content.decode()


def test_tras_5_minutos_se_puede_entrar(anonimo, monkeypatch):
    for _ in range(5):
        entrar(anonimo, "mala")
    import config.entrar as modulo

    ahora = modulo.time.time()
    monkeypatch.setattr(modulo.time, "time", lambda: ahora + 301)
    assert entrar(anonimo, "clave-buena-123").status_code == 302


def test_acertar_reinicia_el_contador(anonimo):
    for _ in range(4):
        entrar(anonimo, "mala")
    assert entrar(anonimo, "clave-buena-123").status_code == 302
    anonimo.logout()
    for _ in range(4):
        entrar(anonimo, "mala")
    assert entrar(anonimo, "clave-buena-123").status_code == 302


# --- #6: retención de archivos ---------------------------------------------------------------
def test_borra_archivos_viejos_y_conserva_el_historial(settings, tmp_path):
    from django.core.files.base import ContentFile

    from config.retencion import limpiar

    settings.MEDIA_ROOT = tmp_path / "media"
    settings.CARPETA_ESCANEOS = tmp_path / "escaneos"
    viejo = Trabajo(nombre_original="cedula.pdf", estado="impreso", total=50)
    viejo.archivo.save("cedula.pdf", ContentFile(b"%PDF-1.4"), save=True)
    Trabajo.objects.filter(pk=viejo.pk).update(creado=timezone.now() - timedelta(days=31))
    pendiente = Trabajo(nombre_original="viejo pendiente.pdf", estado="estimado")
    pendiente.archivo.save("p.pdf", ContentFile(b"%PDF-1.4"), save=True)
    Trabajo.objects.filter(pk=pendiente.pk).update(creado=timezone.now() - timedelta(days=40))
    nuevo = Trabajo(nombre_original="hoy.pdf", estado="impreso")
    nuevo.archivo.save("hoy.pdf", ContentFile(b"%PDF-1.4"), save=True)
    escaneo_viejo = settings.CARPETA_ESCANEOS / "2026-10-01" / "escaneo.pdf"
    escaneo_viejo.parent.mkdir(parents=True)
    escaneo_viejo.write_bytes(b"x")
    import os
    hace = (timezone.now() - timedelta(days=31)).timestamp()
    os.utime(escaneo_viejo, (hace, hace))

    borrados = limpiar(dias=30)
    viejo.refresh_from_db(); pendiente.refresh_from_db(); nuevo.refresh_from_db()
    assert borrados >= 3
    assert not viejo.archivo and viejo.total == 50 and viejo.estado == "impreso"   # la venta se queda
    assert pendiente.estado == "descartado" and not pendiente.archivo
    assert nuevo.archivo and Path(nuevo.archivo.path).exists()
    assert not escaneo_viejo.exists()


def test_la_actualizacion_automatica_no_mantiene_viva_la_sesion(client):
    """La bandeja y las consolas se refrescan solas cada pocos segundos: eso no cuenta como actividad."""
    client.get("/historial/")
    hace = (timezone.now() - timedelta(minutes=10)).timestamp()
    s = client.session
    s["ultima_actividad"] = hace
    s.save()
    client.get("/", HTTP_HX_REQUEST="true", HTTP_HX_TRIGGER="bandeja")
    assert client.session["ultima_actividad"] == hace


def test_sesion_vencida_en_htmx_manda_a_entrar(client):
    client.get("/historial/")
    s = client.session
    s["ultima_actividad"] = (timezone.now() - timedelta(minutes=16)).timestamp()
    s.save()
    r = client.get("/historial/", HTTP_HX_REQUEST="true")
    assert r.headers.get("HX-Redirect", "").startswith("/entrar/")


def test_borra_paginas_escaneadas_viejas(settings, tmp_path):
    from django.core.files.base import ContentFile

    from config.retencion import limpiar
    from escaner.models import Escaneo, PaginaEscaneada

    settings.MEDIA_ROOT = tmp_path / "media"
    settings.CARPETA_ESCANEOS = tmp_path / "escaneos"
    e = Escaneo.objects.create(paginas=1)
    hoja = PaginaEscaneada(escaneo=e, numero=1)
    hoja.imagen.save("p1.png", ContentFile(b"png"), save=True)
    ruta = Path(hoja.imagen.path)
    Escaneo.objects.filter(pk=e.pk).update(creado=timezone.now() - timedelta(days=31))
    limpiar(dias=30)
    e.refresh_from_db()
    assert not ruta.exists() and e.estado == "descartado"


def test_el_vigilante_limpia_una_vez_al_dia(monkeypatch):
    import vigilante_servicio

    llamadas = []
    monkeypatch.setattr("config.retencion.limpiar", lambda dias=None: llamadas.append(dias) or 0)
    tarea = vigilante_servicio.LimpiezaDiaria()
    tarea.quizas(1000.0)
    tarea.quizas(1000.0 + 3600)
    tarea.quizas(1000.0 + 86400 + 1)
    assert len(llamadas) == 2


def test_borra_las_fotos_de_hojas_de_mas_de_2_dias(settings, tmp_path):
    import os
    import time as _t

    from config.retencion import limpiar

    settings.MEDIA_ROOT = tmp_path / "media"
    settings.CARPETA_ESCANEOS = tmp_path / "escaneos"
    vieja = settings.MEDIA_ROOT / "hojas" / ("a" * 32)
    nueva = settings.MEDIA_ROOT / "hojas" / ("b" * 32)
    for c in (vieja, nueva):
        c.mkdir(parents=True)
        (c / "000.jpg").write_bytes(b"x")
    hace = _t.time() - 3 * 86400
    os.utime(vieja / "000.jpg", (hace, hace))
    os.utime(vieja, (hace, hace))
    limpiar(dias=30)
    assert not vieja.exists() and (nueva / "000.jpg").exists()
