"""Busca versiones nuevas en GitHub, las baja, comprueba su huella y abre el instalador.

El instalador lo abre la sesión del usuario (no el servicio SYSTEM): así Windows pide permiso de administrador, y un
empleado con cuenta estándar no puede instalar nada por su cuenta.
"""

import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.request
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from .models import ConfigActualizacion

log = logging.getLogger(__name__)
REPO = "luismiguel0406/printable"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
URL_VALIDA = re.compile(rf"https://github\.com/{re.escape(REPO)}/releases/download/v?[\d.]+/PrintableSetup-[\d.]+\.exe")
CADA, REINTENTO = timedelta(hours=12), timedelta(hours=1)
MAX_TAMANO = 800 * 1024 * 1024
ANTES = "antes de actualizar"
_candado = threading.Lock()
_estado = {"fase": "", "porcentaje": 0, "error": ""}  # fase: "", bajando, copiando, instalando, error


class ErrorActualizar(Exception):
    pass


def poner(**cambios) -> None:
    _estado.update(cambios)


def estado() -> dict:
    return dict(_estado)


# --- versiones -------------------------------------------------------------------------------------------------
def version_actual() -> str:
    try:
        return (Path(settings.BASE_DIR) / "VERSION").read_text("utf-8-sig").strip() or "desarrollo"
    except OSError:
        return "desarrollo"


def numero(version: str) -> tuple[int, int, int]:
    """Las de prueba («0.0.0-ci.78») y las de desarrollo cuentan como la más vieja."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (version or "").strip())
    return tuple(int(n) for n in m.groups()) if m else (0, 0, 0)


def disponible() -> ConfigActualizacion | None:
    c = ConfigActualizacion.cargar()
    return c if c.url and numero(c.version) > numero(version_actual()) else None


# --- buscar ----------------------------------------------------------------------------------------------------
def abrir_url(url: str):
    peticion = urllib.request.Request(url, headers={"User-Agent": "Printable", "Accept": "*/*"})
    return urllib.request.urlopen(peticion, timeout=30)


def _instalador(datos: dict) -> dict | None:
    for a in datos.get("assets") or []:
        huella = re.fullmatch(r"sha256:([0-9a-f]{64})", str(a.get("digest") or ""))
        if huella and URL_VALIDA.fullmatch(str(a.get("browser_download_url") or "")) and str(a.get("name", "")).endswith(".exe"):
            return {"url": a["browser_download_url"], "huella": huella.group(1), "tamano": int(a.get("size") or 0)}
    return None


def buscar(abrir=None) -> bool:
    ahora, c = timezone.now(), ConfigActualizacion.cargar()
    try:
        with (abrir or abrir_url)(API) as r:
            datos = json.loads(r.read(2_000_000))
        instalador = _instalador(datos)
        if numero(datos.get("tag_name")) == (0, 0, 0) or not instalador:
            raise ErrorActualizar("La última versión publicada no trae un instalador válido.")
    except Exception as e:  # noqa: BLE001
        log.info("No se pudo buscar una versión nueva: %s", e)
        if isinstance(e, ErrorActualizar):
            texto = str(e)
        elif getattr(e, "code", None) == 404:
            texto = "Todavía no hay ninguna versión publicada."
        else:
            texto = "No se pudo buscar: revisa la conexión a internet."
        ConfigActualizacion.objects.filter(pk=c.pk).update(error=texto, intento=ahora)
        return False
    ConfigActualizacion.objects.filter(pk=c.pk).update(
        version=datos["tag_name"].lstrip("v"), novedades=str(datos.get("body") or "")[:5000], revisado=ahora, intento=ahora,
        error="", **instalador)
    return True


def tick(abrir=None) -> None:
    c, ahora = ConfigActualizacion.cargar(), timezone.now()
    if c.revisado and ahora - c.revisado < CADA or c.error and c.intento and ahora - c.intento < REINTENTO:
        return
    buscar(abrir)


# --- instalar --------------------------------------------------------------------------------------------------
def carpeta_descarga() -> Path:
    return Path(tempfile.gettempdir()) / "printable-actualizacion"


def _bajar(c: ConfigActualizacion, abrir) -> Path:
    carpeta = carpeta_descarga()
    shutil.rmtree(carpeta, ignore_errors=True)
    carpeta.mkdir(parents=True)
    parcial, sha, leido = carpeta / "bajando.tmp", hashlib.sha256(), 0
    if not URL_VALIDA.fullmatch(c.url) or not 0 < c.tamano <= MAX_TAMANO:
        raise ErrorActualizar("El instalador publicado no es válido.")
    try:
        with (abrir or abrir_url)(c.url) as r, open(parcial, "wb") as f:
            while trozo := r.read(1024 * 256):
                leido += len(trozo)
                if leido > c.tamano:
                    break
                sha.update(trozo)
                f.write(trozo)
                poner(porcentaje=leido * 100 // c.tamano)
    except OSError as e:
        raise ErrorActualizar("Se cortó la descarga. Revisa la conexión a internet y el espacio en el disco, y vuelve a intentarlo.") from e
    if leido != c.tamano or sha.hexdigest() != c.huella:
        shutil.rmtree(carpeta, ignore_errors=True)
        raise ErrorActualizar("El instalador no llegó completo. No se instaló nada: vuelve a intentarlo.")
    final = carpeta / c.url.rsplit("/", 1)[-1]
    parcial.replace(final)
    return final


def copia_antes() -> None:
    from respaldo.copiar import crear_zip

    carpeta = Path(settings.DATOS_DIR) / ANTES
    crear_zip(carpeta / f"Printable {timezone.localtime():%Y-%m-%d %H%M}.zip")
    for viejo in sorted(carpeta.glob("Printable *.zip"))[:-3]:
        viejo.unlink(missing_ok=True)


def abrir_instalador(ruta: Path) -> None:
    if os.name != "nt":
        raise ErrorActualizar("Solo se puede actualizar en Windows.")
    registro = Path(settings.DATOS_DIR) / "logs" / "actualizacion.log"
    # Sin «runas»: el instalador pide el permiso él mismo y así sabe qué usuario debe volver a abrir Printable.
    os.startfile(str(ruta), "open", f'/SILENT /SUPPRESSMSGBOXES /NORESTART /ACTUALIZAR=1 /LOG="{registro}"')


def instalar(abrir=None) -> None:
    try:
        c = disponible()
        if not c:
            raise ErrorActualizar("Ya tienes la última versión.")
        poner(fase="bajando", porcentaje=0, error="")
        ruta = _bajar(c, abrir)
        poner(fase="copiando", porcentaje=100)
        try:
            copia_antes()
        except Exception as e:
            log.exception("No se pudo guardar la copia antes de actualizar")
            raise ErrorActualizar("No se pudo guardar una copia de los datos antes de actualizar, así que no se instaló nada.") from e
        abrir_instalador(ruta)
        poner(fase="instalando")
    except ErrorActualizar as e:
        poner(fase="error", error=str(e))
    except Exception as e:  # noqa: BLE001
        log.exception("Error actualizando")
        poner(fase="error", error=f"No se pudo actualizar ({type(e).__name__}).")


def _instalar_en_hilo() -> None:
    from django.db import connection

    try:
        instalar()
    finally:
        connection.close()
        _candado.release()


def lanzar() -> bool:
    if not _candado.acquire(blocking=False):
        return False
    poner(fase="bajando", porcentaje=0, error="")
    threading.Thread(target=_instalar_en_hilo, name="actualizar", daemon=True).start()
    return True


def _hilo() -> None:
    from django.db import close_old_connections

    shutil.rmtree(carpeta_descarga(), ignore_errors=True)  # el instalador de la vez pasada
    while True:
        close_old_connections()
        try:
            tick()
        except Exception:
            log.exception("Error buscando una versión nueva")
        time.sleep(600)


def iniciar() -> None:
    threading.Thread(target=_hilo, name="buscar-version", daemon=True).start()
