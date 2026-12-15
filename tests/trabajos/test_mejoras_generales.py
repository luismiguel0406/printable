"""Historial de consolas, confirmar antes de imprimir y «Reorganizando» en Varias imágenes en hojas."""
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from trabajos.models import Trabajo

from .test_hojas_vistas import subir as subir_fotos
from .test_views_imprimir import FIX, estimar, subir

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


# --- Historial: consolas alquiladas -----------------------------------------
def test_historial_lista_las_consolas_alquiladas(cliente_empleado):
    from consolas import servicios
    from consolas.models import Cliente, Consola

    sw = Consola.objects.create(nombre="Switch", precio_hora=Decimal("120"), precio_media_hora=Decimal("70"),
                                extra_control_hora=Decimal("40"), extra_control_media_hora=Decimal("25"))
    leo, mia = Cliente.objects.create(nombre="Leo"), Cliente.objects.create(nombre="Mía")
    servicios.iniciar(sw, 60, cliente=leo, controles=3, jugadores=[mia])
    html = cliente_empleado.get(reverse("trabajos:historial")).content.decode()
    seccion = html[html.index("Consolas alquiladas"):]
    assert "Switch" in seccion and "1 h" in seccion and "Leo, Mía" in seccion and "160.00" in seccion
    assert "En uso" in seccion and "×3" in seccion


def test_historial_sin_alquileres(cliente_empleado):
    assert "Todavía no hay alquileres." in cliente_empleado.get(reverse("trabajos:historial")).content.decode()


# --- Imprimir: confirmación --------------------------------------------------
def test_imprimir_pide_confirmacion(client, perfil_glossy_4x6):
    subir(client, "una.pdf", (FIX / "una.pdf").read_bytes())
    t = Trabajo.objects.get()
    html = estimar(client, t, perfil_glossy_4x6, copias=2).content.decode()
    form = html[html.index('action="' + reverse("trabajos:confirmar", args=[t.pk])):]
    form = form[:form.index("</form>")]
    abrir = form[:form.index("<dialog")]
    assert 'type="button"' in abrir and "showModal" in abrir  # el primer botón solo abre la confirmación
    dialogo = form[form.index("<dialog"):]
    assert "¿Imprimir?" in dialogo and "una.pdf" in dialogo and str(perfil_glossy_4x6.impresora) in dialogo
    assert "× 2 copias" in dialogo and "Sí, imprimir" in dialogo and "Cancelar" in dialogo


# --- Varias imágenes en hojas: cargando --------------------------------------
def test_hojas_muestra_reorganizando_mientras_carga(client):
    html = client.get(subir_fotos(client)).content.decode()
    assert 'id="reorganizando"' in html and "Reorganizando las hojas" in html
    assert "hoja-cargando" in html  # cada hoja tiene su marcador mientras llega su imagen
