"""Vuelve a poner un respaldo: en esta PC (algo se dañó) o en una nueva (recién instalada)."""

import logging
import os
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path, PurePosixPath

from django.conf import settings
from django.utils import timezone

from .copiar import MEDIA, PATRON, SUELTOS, ErrorRespaldo, crear_zip, explicar, localizar
from .models import ConfigRespaldo

log = logging.getLogger(__name__)
ANTES = "antes de restaurar"


def disponibles(cfg: ConfigRespaldo) -> list[dict]:
    try:
        carpeta = localizar(cfg) / "Datos"
        archivos = [(f, f.stat().st_size) for f in carpeta.glob("Printable *.zip")] if carpeta.is_dir() else []
    except (ErrorRespaldo, OSError):
        return []
    filas = [{"archivo": f.name, "fecha": datetime.strptime(" ".join(m.groups()), "%Y-%m-%d %H%M"), "tamano": t}
             for f, t in archivos if (m := PATRON.match(f.name))]
    return sorted(filas, key=lambda x: x["fecha"], reverse=True)


def _revisar_base(base: Path) -> None:
    from django.db.migrations.loader import MigrationLoader

    try:
        with closing(sqlite3.connect(base)) as con:
            sana = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            puestas = set(con.execute("SELECT app, name FROM django_migrations"))
    except sqlite3.DatabaseError as e:
        raise ErrorRespaldo("Ese respaldo está dañado. Prueba con otra fecha.") from e
    if not sana:
        raise ErrorRespaldo("Ese respaldo está dañado. Prueba con otra fecha.")
    cargadas = MigrationLoader(None)
    apps = {a for a, _ in cargadas.disk_migrations}
    reemplazadas = {r for m in cargadas.disk_migrations.values() for r in m.replaces}
    if any((a, n) not in cargadas.disk_migrations and (a, n) not in reemplazadas for a, n in puestas if a in apps):
        raise ErrorRespaldo("Ese respaldo es de una versión más nueva de Printable. Instala la última versión y vuelve a intentarlo.")


def _lo_de_esta_pc() -> list:
    """Filas que describen esta PC y no el negocio: no se cambian por las del respaldo."""
    from auditoria.models import Latido
    from cuadre.models import ConfigCuadre
    from ia.models import ConfigIA
    from paypal.models import ConfigPayPal

    campos = {ConfigRespaldo: [f.name for f in ConfigRespaldo._meta.fields if f.name != "id"],
              Latido: ["ultimo", "eventos_hasta"],               # si no, inventaría días «sin vigilancia»
              ConfigCuadre: ["clave_guardada", "ultimo_dia"],    # las contraseñas no están en el respaldo
              ConfigPayPal: ["secret_guardado"], ConfigIA: ["clave_guardada"]}
    return [(m, m.objects.filter(pk=1).values(*c).first() or {c0: m._meta.get_field(c0).get_default() for c0 in c})
            for m, c in campos.items()]


def _poner_base(base: Path) -> None:
    from django.core.management import call_command
    from django.db import connection

    guardado = _lo_de_esta_pc()
    connection.close()
    with closing(sqlite3.connect(base)) as origen, \
            closing(sqlite3.connect(settings.DATABASES["default"]["NAME"], timeout=30)) as viva:
        origen.backup(viva)
        viva.execute("PRAGMA journal_mode=WAL")
    call_command("migrate", interactive=False, verbosity=0)
    for modelo, valores in guardado:
        modelo.objects.update_or_create(pk=1, defaults=valores)


def _poner_archivos(z: zipfile.ZipFile) -> None:
    datos, media = Path(settings.DATOS_DIR), Path(settings.MEDIA_ROOT)
    for nombre in z.namelist():
        partes = PurePosixPath(nombre).parts
        if nombre in SUELTOS:
            destino = datos / nombre
        elif len(partes) > 2 and partes[0] == "media" and partes[1] in MEDIA and ".." not in partes and "\\" not in nombre:
            destino = media.joinpath(*partes[1:])
        else:
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(z.read(nombre))


def _carpeta_documentos_utilizable() -> None:
    """En una PC nueva puede no existir el disco donde estaban los documentos: se vuelve a la carpeta de siempre."""
    from documentos.carpeta import olvidar_raiz, raiz
    from documentos.models import ConfigDocumentos

    olvidar_raiz()
    try:
        raiz().mkdir(parents=True, exist_ok=True)
    except OSError:
        cfg = ConfigDocumentos.cargar()
        cfg.ruta = ""
        cfg.save()
        raiz().mkdir(parents=True, exist_ok=True)


def _codigo(nombre: str) -> str:
    return nombre.rsplit("(", 1)[-1].rstrip(")") if nombre.endswith(")") and "(" in nombre else ""


def _poner_documentos(copia: Path) -> int:
    """Trae los documentos que faltan. Los que ya están en la PC no se tocan."""
    from documentos.carpeta import raiz

    puestos = 0
    for coleccion in sorted(d for d in copia.iterdir() if d.is_dir()) if copia.is_dir() else []:
        base = raiz() / coleccion.name
        base.mkdir(parents=True, exist_ok=True)
        hay = {c for d in base.iterdir() if d.is_dir() and (c := _codigo(d.name))}
        for cosa in coleccion.iterdir():
            codigo = _codigo(cosa.name) if cosa.is_dir() else ""
            if codigo:
                if codigo not in hay:
                    shutil.copytree(cosa, base / cosa.name, dirs_exist_ok=True)
                    puestos += 1
            elif cosa.is_dir():
                for f in cosa.rglob("*"):
                    destino = base / f.relative_to(coleccion)
                    if f.is_file() and not destino.exists():
                        destino.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(f, destino)
            elif not (base / cosa.name).exists():
                shutil.copy2(cosa, base / cosa.name)
    return puestos


def _descartar_sin_archivo() -> None:
    from trabajos.models import Trabajo

    for t in Trabajo.objects.filter(estado="estimado"):
        if not t.archivo or not os.path.exists(t.archivo.path):
            Trabajo.objects.filter(pk=t.pk).update(estado="descartado")


def _restaurar(archivo: str) -> dict:
    cfg = ConfigRespaldo.cargar()
    carpeta = localizar(cfg)
    origen = carpeta / "Datos" / archivo
    if not PATRON.match(archivo) or not origen.is_file():
        raise ErrorRespaldo("No encuentro ese respaldo.")
    with tempfile.TemporaryDirectory(prefix="restaurar-") as tmp:
        try:
            with zipfile.ZipFile(origen) as z:
                if z.testzip():
                    raise zipfile.BadZipFile
                z.extract("db.sqlite3", tmp)
        except (zipfile.BadZipFile, KeyError) as e:
            raise ErrorRespaldo("Ese respaldo está dañado. Prueba con otra fecha.") from e
        _revisar_base(Path(tmp) / "db.sqlite3")
        antes = Path(settings.DATOS_DIR) / ANTES
        crear_zip(antes / f"Printable {timezone.localtime():%Y-%m-%d %H%M}.zip")   # por si se arrepiente
        for viejo in sorted(antes.glob("Printable *.zip"))[:-3]:
            viejo.unlink(missing_ok=True)
        _poner_base(Path(tmp) / "db.sqlite3")
        with zipfile.ZipFile(origen) as z:
            _poner_archivos(z)
    _carpeta_documentos_utilizable()
    documentos = _poner_documentos(carpeta / "Documentos")
    _descartar_sin_archivo()
    return {"documentos": documentos}


def restaurar(archivo: str) -> dict:
    try:
        r = _restaurar(archivo)
    except (ErrorRespaldo, OSError) as e:
        texto = str(e) if isinstance(e, ErrorRespaldo) else explicar(e)
        ConfigRespaldo.objects.filter(pk=1).update(restaurado=f"No se restauró: {texto}"[:400])
        raise ErrorRespaldo(texto) from e
    m = PATRON.match(archivo)
    fecha = datetime.strptime(" ".join(m.groups()), "%Y-%m-%d %H%M")
    n = r["documentos"]
    ConfigRespaldo.objects.filter(pk=1).update(
        por_decidir=False,
        restaurado=f"Restaurado el respaldo del {fecha:%d/%m/%Y %I:%M %p}. "
                   + ("No faltaba ningún documento." if not n else "Volvió 1 documento que faltaba." if n == 1
                      else f"Volvieron {n} documentos que faltaban.") + " Reinicia la PC para terminar.")
    return r
