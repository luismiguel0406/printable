"""Revisión de seguridad del 24 de diciembre de 2026: una prueba por hallazgo."""
import os
import re
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from django.contrib.auth.models import User
from django.urls import URLPattern, get_resolver, reverse
from django.utils import timezone

RAIZ = Path(__file__).resolve().parent.parent
USUARIOS = "S-1-5-32-545"


# --- 1. la carpeta de las claves -------------------------------------------------------------------------------
def test_los_permisos_del_instalador_no_tocan_la_carpeta_protegida(tmp_path):
    from instalador.configurar import comandos_permisos_datos

    for d in ("media", "protegido", "logs"):
        (tmp_path / d).mkdir()
    (tmp_path / "db.sqlite3").write_text("")
    comandos = comandos_permisos_datos(tmp_path)
    assert comandos[0] == ["icacls", str(tmp_path), "/grant", f"*{USUARIOS}:(OI)(CI)M", "/C", "/Q"]   # sin /T
    assert {c[1] for c in comandos[1:]} == {str(tmp_path / n) for n in ("media", "logs", "db.sqlite3")}


def test_proteger_rehace_los_permisos_desde_cero(tmp_path):
    from config.protegido import comandos_proteger

    texto = [" ".join(c[2:]) for c in comandos_proteger(tmp_path)]
    assert texto[0].startswith("/setowner *S-1-5-32-544 /T") and texto[1].startswith("/reset /T")
    assert "/inheritance:r" in texto[2] and USUARIOS not in " ".join(texto)


def test_el_instalador_crea_y_cierra_la_carpeta_antes_que_nadie(tmp_path, monkeypatch):
    from instalador import configurar

    monkeypatch.setenv("PUBLIC", str(tmp_path / "Public"))
    monkeypatch.setenv("PRINTABLE_DATOS", str(tmp_path / "datos"))
    (tmp_path / "datos").mkdir()
    hechos = []
    monkeypatch.setattr(configurar, "_ejecutar", lambda c, **k: hechos.append(c))
    configurar.permisos()
    assert (tmp_path / "datos" / "protegido").is_dir()
    assert any(c[1] == str(tmp_path / "datos" / "protegido") and "/inheritance:r" in c for c in hechos)


@pytest.mark.skipif(os.name != "nt", reason="permisos de Windows")
def test_en_windows_actualizar_no_abre_las_claves_y_repara_las_que_quedaron_abiertas(tmp_path):
    from config.protegido import proteger
    from instalador.configurar import comandos_permisos_datos

    protegido = tmp_path / "protegido"
    protegido.mkdir()
    (protegido / "correo.clave").write_text("x")

    def abierta():
        s = "".join(subprocess.run(["icacls", str(r)], capture_output=True, text=True).stdout
                    for r in (protegido, protegido / "correo.clave"))
        return "Users:" in s
    # como la dejaba el instalador viejo
    subprocess.run(["icacls", str(tmp_path), "/grant", f"*{USUARIOS}:(OI)(CI)M", "/T"], capture_output=True)
    assert abierta()
    proteger(protegido)
    assert not abierta()
    for c in comandos_permisos_datos(tmp_path):
        subprocess.run(c, capture_output=True, check=True)
    assert not abierta() and (protegido / "correo.clave").read_text() == "x"


# --- 2. nada sin sesión ----------------------------------------------------------------------------------------
SIN_SESION = {"primer-uso/", "entrar/", "favicon.ico", "consolas/muro/tv/", "consolas/muro/tv/nuevos/", "actualizar/estado/",
              "respaldo/avance/", r"^static/(?P<path>.*)$", "admin/login/"}


def _rutas(patrones, antes=""):
    for p in patrones:
        if isinstance(p, URLPattern):
            yield antes + str(p.pattern), p.callback
        elif not str(p.pattern).startswith("admin"):
            yield from _rutas(p.url_patterns, antes + str(p.pattern))


def test_solo_estas_paginas_abren_sin_sesion():
    abiertas = {r for r, v in _rutas(get_resolver().url_patterns) if getattr(v, "login_required", True) is False}
    assert abiertas == SIN_SESION


def test_archivos_de_clientes_piden_sesion(db, cliente_anonimo, cliente_empleado):
    r = cliente_anonimo.get("/media/trabajos/cedula.pdf")
    assert r.status_code == 302 and r["Location"].startswith("/entrar/")
    assert cliente_empleado.get("/media/trabajos/no-existe.pdf").status_code == 404


# --- 3. /admin/ con el mismo freno -----------------------------------------------------------------------------
def test_admin_entra_por_la_misma_puerta(db, cliente_anonimo):
    User.objects.create_superuser("jefe", "", "clave-buena-9")
    r = cliente_anonimo.get("/admin/login/?next=/admin/")
    assert r.status_code == 302 and r["Location"] == "/entrar/?next=/admin/"
    cliente_anonimo.post("/admin/login/", {"username": "jefe", "password": "clave-buena-9"})
    assert "_auth_user_id" not in cliente_anonimo.session


# --- 4. la limpieza solo borra lo de Printable -----------------------------------------------------------------
def test_no_borra_archivos_de_fuera_aunque_la_base_lo_diga(db, tmp_path, settings):
    from config import retencion
    from trabajos.models import Trabajo

    settings.MEDIA_ROOT, settings.CARPETA_ESCANEOS = tmp_path / "media", tmp_path / "escaneos"
    settings.MEDIA_ROOT.mkdir()
    fuera, dentro = tmp_path / "sistema.dll", settings.MEDIA_ROOT / "viejo.pdf"
    fuera.write_text("x"); dentro.write_text("x")
    for ruta in (fuera, settings.MEDIA_ROOT / ".." / "sistema.dll", dentro):
        t = Trabajo.objects.create(nombre_original="x", origen="subido", ruta_normalizada=str(ruta), paginas=1)
        Trabajo.objects.filter(pk=t.pk).update(creado=timezone.now() - timedelta(days=40))
    retencion.limpiar()
    assert fuera.exists() and not dentro.exists()


def test_audio_con_ruta_tramposa_no_sale_de_su_carpeta(db):
    from curriculos import almacen
    from curriculos import datos as D

    cv = almacen.crear(cliente="Ana", datos={**D.vacio(), "nombre": "Ana"})
    for malo in ("../../otro.txt", "..\\..\\otro.txt", "/etc/passwd", "C:\\Windows\\x.dll"):
        assert almacen.Transcripcion(pk=1, archivo=malo).ruta(cv.pk) is None
    assert almacen.Transcripcion(pk=1, archivo="nota.opus").ruta(cv.pk).name == "nota.opus"


def test_el_servicio_con_permisos_de_sistema_ya_no_borra_archivos():
    assert "retencion" not in (RAIZ / "vigilante_servicio.py").read_text("utf-8")
    assert "limpieza" in (RAIZ / "config" / "servir.py").read_text("utf-8").lower()


# --- 6. sesión del dueño y versiones fijas ---------------------------------------------------------------------
def test_todo_lo_que_se_refresca_solo_esta_en_la_lista():
    from config.sesion import REFRESCOS_AUTOMATICOS

    vistos = set()
    for f in RAIZ.glob("*/templates/**/*.html"):
        for etiqueta in re.findall(r"<\w+[^>]*?hx-trigger=\"[^\"]*every \d+s[^>]*>", re.sub(r"\{%.*?%\}", " ", f.read_text("utf-8"))):
            m = re.search(r"\bid=\"([\w-]+)\"", etiqueta)
            assert m, f"{f.name}: lo que se refresca solo necesita id"
            vistos.add(m.group(1))
    assert len(vistos) >= 7 and vistos <= REFRESCOS_AUTOMATICOS


@pytest.mark.parametrize("url,trigger", [("documentos_importar", "estado-importacion"), ("documentos_ia", "estado-ia"),
                                          ("actualizar_estado", None), ("respaldo:avance", None)])
def test_los_sondeos_no_alargan_la_sesion_del_dueno(client, url, trigger):
    client.get("/papeleria/")
    s = client.session
    s["ultima_actividad"] = viejo = timezone.now().timestamp() - 600
    s.save()
    client.get(reverse(url), **({"HTTP_HX_REQUEST": "true", "HTTP_HX_TRIGGER": trigger} if trigger else {}))
    assert client.session["ultima_actividad"] == viejo
    client.get("/papeleria/")
    assert client.session["ultima_actividad"] > viejo


def test_librerias_con_version_y_huella_fijas():
    texto = (RAIZ / "requirements-windows.lock").read_text("utf-8")
    paquetes = re.findall(r"^([A-Za-z][\w.-]*)==", texto, re.M)
    assert {"django", "pillow", "pymupdf", "waitress", "pywin32", "winrt-runtime"} <= {p.lower() for p in paquetes}
    assert "pytest" not in paquetes and texto.count("--hash=sha256:") >= len(paquetes)
    assert "--require-hashes" in (RAIZ / "instalador" / "construir.ps1").read_text("utf-8")


def test_el_flujo_de_github_da_el_minimo_de_permisos():
    y = (RAIZ / ".github" / "workflows" / "instalador.yml").read_text("utf-8")
    assert y.index("contents: read") < y.index("jobs:") < y.index("contents: write")
    assert all(re.search(r"@[0-9a-f]{40}\b", u) for u in re.findall(r"uses: .*", y))
