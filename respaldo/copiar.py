"""Hace el respaldo: la base de datos en un .zip con fecha y los documentos copiados tal cual.

Destino (un USB o una carpeta de Google Drive / OneDrive):
  Respaldo de Printable/
    printable-respaldo.json     la marca: sin ella no se escribe nada (los clientes conectan sus USB a esta PC)
    Datos/Printable AAAA-MM-DD HHMM.zip
    Documentos/…                copia de los currículums y cartas; cada vez se copia solo lo que cambió
    Anteriores/AAAA-MM-DD/…     lo que se cambió o se borró, por 60 días
"""

import errno
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from .models import ConfigRespaldo

log = logging.getLogger(__name__)
NOMBRE = "Respaldo de Printable"
MARCA = "printable-respaldo.json"
PATRON = re.compile(r"^Printable (\d{4}-\d{2}-\d{2}) (\d{4})\.zip$")
MEDIA = ("curriculos", "cartas", "consolas")   # plantillas de Word y fotos de consolas; no lo que imprimen los clientes
SUELTOS = (".clave_secreta", "programas_escaneo.txt")
DIAS, MESES, DIAS_ANTERIORES = 14, 12, 60


class ErrorRespaldo(Exception):
    pass


def explicar(e: OSError) -> str:
    if e.errno == errno.ENOSPC or getattr(e, "winerror", None) in (39, 112):
        return "No queda espacio en la carpeta del respaldo."
    if isinstance(e, PermissionError):
        return "Windows no deja escribir en la carpeta del respaldo."
    return f"No se pudo escribir en la carpeta del respaldo ({e.strerror or e})."


# --- destino ---------------------------------------------------------------------------------------------------
def unidades() -> list[Path]:
    if os.name != "nt":
        return []
    return [Path(f"{letra}:\\") for letra in "DEFGHIJKLMNOPQRSTUVWXYZC" if os.path.exists(f"{letra}:\\")]


def _marca_de(carpeta: Path) -> str:
    try:
        return str(json.loads((carpeta / MARCA).read_text("utf-8")).get("id") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def localizar(cfg: ConfigRespaldo) -> Path:
    """La carpeta del respaldo, comprobada por su marca. Si el USB cambió de letra, la busca en las demás."""
    if not cfg.ruta or not cfg.marca:
        raise ErrorRespaldo("Todavía no se ha elegido dónde guardar el respaldo.")
    ruta = Path(cfg.ruta)
    for candidata in (ruta, *(u / ruta.relative_to(ruta.anchor) for u in unidades())):
        if _marca_de(candidata) == cfg.marca:
            return candidata
    raise ErrorRespaldo(f"No encuentro la carpeta del respaldo ({ruta}). Si es un USB, conéctalo.")


def _dentro(a: Path, b: Path) -> bool:
    a, b = a.resolve(), b.resolve()
    return a == b or b in a.parents


def configurar(ruta, hora=None) -> ConfigRespaldo:
    from documentos.carpeta import raiz

    ruta = Path(str(ruta).strip().strip('"'))
    if not ruta.is_absolute():
        raise ErrorRespaldo("Escribe la ruta completa de la carpeta, por ejemplo E:\\ o C:\\Users\\Luis\\Mi unidad.")
    if not ruta.is_dir():
        raise ErrorRespaldo("No encuentro esa carpeta. Si es un USB, conéctalo primero.")
    destino = ruta if ruta.name == NOMBRE or _marca_de(ruta) else ruta / NOMBRE
    for origen in (Path(settings.DATOS_DIR), raiz()):
        if _dentro(destino, origen) or _dentro(origen, destino):
            raise ErrorRespaldo("Esa es la misma carpeta donde Printable guarda sus datos. Elige un USB o una carpeta de la nube.")
    try:
        destino.mkdir(exist_ok=True)
        marca = _marca_de(destino)
        if not marca:
            marca = uuid.uuid4().hex
            (destino / MARCA).write_text(json.dumps({"id": marca, "nota": "No borres este archivo: Printable lo usa "
                                                     "para reconocer su respaldo."}, ensure_ascii=False), "utf-8")
    except OSError as e:
        raise ErrorRespaldo(explicar(e)) from e
    cfg = ConfigRespaldo.cargar()
    if cfg.marca != marca:
        cfg.ultimo_ok, cfg.creado, cfg.resumen = None, timezone.now(), ""
        cfg.por_decidir = any((destino / "Datos").glob("Printable *.zip"))
    cfg.ruta, cfg.marca, cfg.ultimo_error, cfg.ultimo_intento = str(destino), marca, "", None
    if hora:
        cfg.hora = hora
    cfg.save()
    return cfg


def mismo_disco(cfg: ConfigRespaldo) -> bool:
    """¿Está en el mismo disco que Printable? (las carpetas de la nube no cuentan: se copian a internet)"""
    if re.search(r"onedrive|google ?drive|mi unidad|my drive|dropbox", cfg.ruta, re.I):
        return False
    try:
        return os.stat(localizar(cfg)).st_dev == os.stat(settings.DATOS_DIR).st_dev
    except (OSError, ErrorRespaldo):
        return False


# --- base de datos ---------------------------------------------------------------------------------------------
def copiar_base(destino: Path) -> None:
    """Copia consistente aunque se esté vendiendo en ese momento (copia en línea de SQLite)."""
    from django.db import connection

    if connection.in_atomic_block:  # SQLite esperaría para siempre a que termine nuestra propia transacción
        raise RuntimeError("El respaldo no se puede hacer dentro de una transacción.")
    connection.ensure_connection()
    with closing(sqlite3.connect(destino)) as copia:
        connection.connection.backup(copia)
        copia.execute("PRAGMA journal_mode=DELETE")
        copia.execute("DELETE FROM django_session")  # las sesiones abiertas no se guardan
        copia.commit()
        if copia.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ErrorRespaldo("La base de datos tiene un daño y no se pudo copiar. Avísale a quien mantiene Printable.")


def crear_zip(destino: Path) -> None:
    datos, media = Path(settings.DATOS_DIR), Path(settings.MEDIA_ROOT)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="respaldo-") as tmp:
        base, local = Path(tmp) / "db.sqlite3", Path(tmp) / "respaldo.zip"
        copiar_base(base)
        with zipfile.ZipFile(local, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(base, "db.sqlite3")
            z.writestr("info.json", json.dumps({"hecho": timezone.localtime().isoformat(timespec="seconds")}))
            for nombre in SUELTOS:
                if (datos / nombre).is_file():
                    z.write(datos / nombre, nombre)
            for carpeta in MEDIA:
                for f in sorted((media / carpeta).rglob("*")):
                    if f.is_file():
                        z.write(f, "media/" + f.relative_to(media).as_posix())
        parcial = destino.with_name(".tmp-" + destino.name)
        try:
            shutil.copyfile(local, parcial)
            with zipfile.ZipFile(parcial) as z:  # se vuelve a leer ya en el USB: que de verdad quedó bien
                if z.testzip():
                    raise ErrorRespaldo("El respaldo quedó dañado al copiarlo. Puede ser el USB: prueba con otro.")
            os.replace(parcial, destino)
        except zipfile.BadZipFile as e:
            raise ErrorRespaldo("El respaldo quedó dañado al copiarlo. Puede ser el USB: prueba con otro.") from e
        finally:
            parcial.unlink(missing_ok=True)


def a_conservar(nombres: list[str]) -> set[str]:
    """El último de cada día (14 días) y el último de cada mes (12 meses)."""
    por_dia: dict[str, str] = {}
    for n in sorted(nombres):
        if m := PATRON.match(n):
            por_dia[m.group(1)] = n
    por_mes: dict[str, str] = {}
    for dia in sorted(por_dia):
        por_mes[dia[:7]] = por_dia[dia]
    return ({por_dia[d] for d in sorted(por_dia, reverse=True)[:DIAS]}
            | {por_mes[m] for m in sorted(por_mes, reverse=True)[:MESES]})


# --- documentos ------------------------------------------------------------------------------------------------
def _se_copia(rel: Path) -> bool:
    return not ("audios" in rel.parts[:-1] or rel.name.startswith((".tmp-", "~$")))


def _archivos(base: Path) -> dict[Path, os.stat_result]:
    return {f.relative_to(base): f.stat() for f in base.rglob("*") if f.is_file() and _se_copia(f.relative_to(base))}


def _apartar(archivo: Path, rel: Path, anteriores: Path) -> None:
    viejo = anteriores / rel
    if viejo.exists():      # del mismo día se queda la primera versión
        archivo.unlink()
        return
    viejo.parent.mkdir(parents=True, exist_ok=True)
    os.replace(archivo, viejo)


def copiar_documentos(destino: Path, anteriores: Path) -> tuple[int, list[str]]:
    from documentos.carpeta import raiz

    origen = raiz()
    ya = _archivos(destino) if destino.is_dir() else {}
    if not origen.is_dir():
        if ya:
            raise ErrorRespaldo(f"No encuentro la carpeta de documentos de Printable ({origen}). La copia anterior no se tocó.")
        return 0, []
    hay = _archivos(origen)
    if ya and not hay:
        raise ErrorRespaldo(f"La carpeta de documentos de Printable ({origen}) está vacía y la copia no. La copia no se tocó: "
                            "si los perdiste, restáuralos.")
    copiados, ocupados = 0, []
    for rel, st in hay.items():
        viejo = ya.get(rel)
        if viejo and viejo.st_size == st.st_size and abs(viejo.st_mtime - st.st_mtime) <= 2:  # los USB (FAT) redondean a 2 s
            continue
        final = destino / rel
        parcial = final.with_name(".tmp-" + final.name)
        try:
            final.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origen / rel, parcial)
            if viejo:
                _apartar(final, rel, anteriores)
            os.replace(parcial, final)
            copiados += 1
        except (PermissionError, FileNotFoundError):  # abierto en Word o recién borrado: queda para la próxima
            ocupados.append(str(rel))
            parcial.unlink(missing_ok=True)
        except OSError:
            parcial.unlink(missing_ok=True)
            raise
    for rel in ya.keys() - hay.keys():
        _apartar(destino / rel, rel, anteriores)
    for d in sorted((d for d in destino.rglob("*") if d.is_dir()), key=lambda d: len(d.parts), reverse=True):
        try:
            d.rmdir()  # solo si quedó vacía
        except OSError:
            pass
    return copiados, ocupados


def _limpiar(carpeta: Path, hoy: date) -> None:
    nombres = [f.name for f in (carpeta / "Datos").glob("Printable *.zip")]
    quedan = a_conservar(nombres)
    for n in nombres:
        if PATRON.match(n) and n not in quedan:
            (carpeta / "Datos" / n).unlink(missing_ok=True)
    if (carpeta / "Anteriores").is_dir():
        for d in (carpeta / "Anteriores").iterdir():
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d.name) and date.fromisoformat(d.name) < hoy - timedelta(days=DIAS_ANTERIORES):
                shutil.rmtree(d, ignore_errors=True)


# --- todo junto ------------------------------------------------------------------------------------------------
def respaldar(ahora: datetime | None = None) -> dict:
    ahora = ahora or timezone.now()
    local = timezone.localtime(ahora)
    cfg = ConfigRespaldo.cargar()
    try:
        carpeta = localizar(cfg)
        archivo = carpeta / "Datos" / f"Printable {local:%Y-%m-%d %H%M}.zip"
        crear_zip(archivo)
        copiados, ocupados = copiar_documentos(carpeta / "Documentos", carpeta / "Anteriores" / f"{local:%Y-%m-%d}")
        _limpiar(carpeta, local.date())
        total = sum(1 for _ in (carpeta / "Documentos").rglob("datos.json"))
    except (ErrorRespaldo, OSError) as e:
        texto = str(e) if isinstance(e, ErrorRespaldo) else explicar(e)
        ConfigRespaldo.objects.filter(pk=cfg.pk).update(ultimo_error=texto[:400], ultimo_intento=ahora)
        raise ErrorRespaldo(texto) from e
    resumen = f"Base de datos y {total} documento{'' if total == 1 else 's'}."
    if ocupados:
        resumen += f" {len(ocupados)} archivo(s) estaban abiertos y se copian en el próximo."
    ConfigRespaldo.objects.filter(pk=cfg.pk).update(ultimo_ok=ahora, ultimo_intento=ahora, ultimo_error="", resumen=resumen,
                                                    por_decidir=False, restaurado="", ruta=str(carpeta))
    return {"archivo": archivo.name, "copiados": copiados, "ocupados": ocupados}
