"""Aviso de versión nueva y actualización desde Printable (GitHub Releases, repositorio público)."""
import hashlib
import io
import json
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from actualizar import servicio
from actualizar.models import ConfigActualizacion

pytestmark = pytest.mark.django_db
EXE = b"MZ" + b"instalador" * 5000
BASE = "https://github.com/luismiguel0406/printable/releases/download/v1.0.90/"


def version(v="v1.0.90", contenido=EXE, **asset):
    a = {"name": "PrintableSetup-1.0.90.exe", "size": len(contenido), "browser_download_url": BASE + "PrintableSetup-1.0.90.exe",
         "digest": "sha256:" + hashlib.sha256(contenido).hexdigest(), **asset}
    return {"tag_name": v, "body": "- Respaldo diario\n- Actualizar desde Printable", "assets": [a]}


class Web:
    """Internet de mentira."""

    def __init__(self, api=None, exe=EXE, error=None):
        self.api, self.exe, self.error, self.pedidos = api or version(), exe, error, []

    def __call__(self, url):
        self.pedidos.append(url)
        if self.error:
            raise self.error
        return io.BytesIO(json.dumps(self.api).encode() if "api.github.com" in url else self.exe)


@pytest.fixture(autouse=True)
def entorno(settings, tmp_path, monkeypatch):
    settings.DATOS_DIR = tmp_path / "datos"
    settings.DATOS_DIR.mkdir()
    settings.MEDIA_ROOT = settings.DATOS_DIR / "media"
    monkeypatch.setattr(servicio, "carpeta_descarga", lambda: tmp_path / "bajada")
    monkeypatch.setattr(servicio, "version_actual", lambda: "1.0.80")
    monkeypatch.setattr(servicio, "copia_antes", lambda: None)
    servicio.poner(fase="", porcentaje=0, error="")
    yield
    servicio.poner(fase="", porcentaje=0, error="")


@pytest.mark.parametrize("a,b,mayor", [("1.0.90", "1.0.80", True), ("v1.0.100", "1.0.99", True), ("1.0.80", "1.0.80", False),
                                        ("1.0.79", "1.0.80", False), ("1.0.81", "0.0.0-ci.78", True), ("0.0.0-ci.90", "1.0.80", False),
                                        ("basura", "1.0.80", False)])
def test_comparar_versiones(a, b, mayor):
    assert (servicio.numero(a) > servicio.numero(b)) is mayor


def test_buscar_encuentra_la_nueva():
    assert servicio.buscar(Web()) is True
    c = ConfigActualizacion.cargar()
    assert (c.version, c.error) == ("1.0.90", "") and "Respaldo diario" in c.novedades and c.revisado
    assert servicio.disponible().version == "1.0.90"


def test_ya_actualizado_no_avisa(monkeypatch):
    servicio.buscar(Web())
    monkeypatch.setattr(servicio, "version_actual", lambda: "1.0.90")
    assert servicio.disponible() is None


def test_sin_internet_no_borra_lo_que_ya_sabia():
    servicio.buscar(Web())
    assert servicio.buscar(Web(error=OSError("sin red"))) is False
    assert "internet" in ConfigActualizacion.cargar().error and servicio.disponible().version == "1.0.90"


@pytest.mark.parametrize("malo", [{"browser_download_url": "https://otro.com/x.exe"}, {"digest": None}, {"digest": "md5:1"},
                                  {"name": "otra-cosa.zip"},
                                  {"browser_download_url": "https://github.com/luismiguel0406/printable/releases/download/../../../otro/x.exe"}])
def test_solo_acepta_el_instalador_del_repositorio_con_su_huella(malo):
    servicio.buscar(Web(version(**malo)))
    assert servicio.disponible() is None


def test_revisa_dos_veces_al_dia():
    web = Web()
    servicio.tick(web); servicio.tick(web)
    assert len(web.pedidos) == 1
    ConfigActualizacion.objects.update(revisado=timezone.now() - timedelta(hours=13))
    servicio.tick(web)
    assert len(web.pedidos) == 2


def test_instalar_baja_comprueba_copia_y_abre(monkeypatch):
    abiertos, orden = [], []
    monkeypatch.setattr(servicio, "copia_antes", lambda: orden.append("copia"))
    monkeypatch.setattr(servicio, "abrir_instalador", lambda ruta: (orden.append("abrir"), abiertos.append(ruta.read_bytes())))
    servicio.buscar(Web())
    servicio.instalar(Web())
    assert abiertos == [EXE] and orden == ["copia", "abrir"] and servicio.estado()["fase"] == "instalando"


@pytest.mark.parametrize("exe", [EXE[:-1] + b"X", EXE + b"mas", EXE[:100]])
def test_archivo_alterado_o_incompleto_no_se_abre(monkeypatch, tmp_path, exe):
    monkeypatch.setattr(servicio, "abrir_instalador", lambda ruta: pytest.fail("no debía abrirse"))
    servicio.buscar(Web())
    servicio.instalar(Web(exe=exe))
    e = servicio.estado()
    assert e["fase"] == "error" and "no llegó completo" in e["error"] and not list((tmp_path / "bajada").glob("*.exe"))


def test_si_falla_la_copia_no_actualiza(monkeypatch):
    monkeypatch.setattr(servicio, "abrir_instalador", lambda ruta: pytest.fail("no debía abrirse"))
    monkeypatch.setattr(servicio, "copia_antes", lambda: (_ for _ in ()).throw(OSError("disco lleno")))
    servicio.buscar(Web())
    servicio.instalar(Web())
    assert servicio.estado()["fase"] == "error" and "copia" in servicio.estado()["error"]


# --- pantalla --------------------------------------------------------------------------------------------------
def test_empleado_no_ve_nada(cliente_empleado):
    servicio.buscar(Web())
    assert reverse("actualizar") not in cliente_empleado.get("/papeleria/").content.decode()
    assert cliente_empleado.get(reverse("actualizar")).status_code == 403
    assert cliente_empleado.post(reverse("actualizar"), {"accion": "instalar"}).status_code == 403


def test_el_dueno_ve_el_aviso_solo_si_hay(client):
    html = client.get("/papeleria/").content.decode()
    assert "Versión 1.0.80" in html and "Actualizar a" not in html
    servicio.buscar(Web())
    assert "Actualizar a 1.0.90" in client.get("/papeleria/").content.decode()


def test_pagina_y_boton(client, monkeypatch):
    lanzado = []
    monkeypatch.setattr(servicio, "lanzar", lambda: lanzado.append(1))
    servicio.buscar(Web())
    html = client.get(reverse("actualizar")).content.decode()
    assert "Respaldo diario" in html and "Actualizar ahora" in html
    client.post(reverse("actualizar"), {"accion": "instalar"})
    assert lanzado == [1]


def test_novedades_no_meten_html(client):
    servicio.buscar(Web({**version(), "body": "<script>alert(1)</script>"}))
    assert "<script>alert(1)" not in client.get(reverse("actualizar")).content.decode()


def test_buscar_ahora(client, monkeypatch):
    monkeypatch.setattr(servicio, "abrir_url", Web())
    r = client.post(reverse("actualizar"), {"accion": "buscar"}, follow=True)
    assert "1.0.90" in r.content.decode()


def test_estado_para_la_espera(db, cliente_anonimo):
    assert cliente_anonimo.get(reverse("actualizar_estado")).json() == {"version": "1.0.80", "fase": "", "porcentaje": 0, "error": ""}
