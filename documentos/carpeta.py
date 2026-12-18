"""Los documentos de los clientes (currículums y cartas) viven en una carpeta de la PC, uno por subcarpeta.

Cada subcarpeta se llama «<título> (<CÓDIGO>)» y guarda datos.json; el código no cambia aunque cambie el nombre.
"""

import json
import os
import re
import secrets
import shutil
import tempfile
import threading
from pathlib import Path

from django.conf import settings

ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin 0/O ni 1/I
RESERVADOS = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
_candados: dict[str, threading.Lock] = {}
_candado_global = threading.Lock()


def raiz() -> Path:
    from .models import ConfigDocumentos

    ruta = ConfigDocumentos.objects.filter(pk=1).values_list("ruta", flat=True).first()
    return Path(ruta) if ruta else Path(settings.CARPETA_DOCUMENTOS)


def nuevo_codigo() -> str:
    return "".join(secrets.choice(ALFABETO) for _ in range(6))


def nombre_valido(texto: str) -> str:
    limpio = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", texto or "")
    limpio = " ".join(limpio.split())[:80].strip(" .")
    if not limpio:
        return "Sin nombre"
    return limpio + "_" if limpio.upper() in RESERVADOS else limpio


def candado(clave: str) -> threading.Lock:
    with _candado_global:
        return _candados.setdefault(clave, threading.Lock())


def escribir_json_atomico(ruta: Path, contenido) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ruta.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(contenido, f, ensure_ascii=False, indent=1, default=str)
        os.replace(tmp, ruta)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def leer_json(ruta: Path, defecto=None):
    try:
        return json.loads(Path(ruta).read_text("utf-8"))
    except (OSError, ValueError):
        return defecto


class Coleccion:
    """Una carpeta de documentos («Currículums» o «Cartas»)."""

    def __init__(self, nombre: str):
        self.nombre = nombre

    @property
    def base(self) -> Path:
        return raiz() / self.nombre

    def ruta(self, codigo: str) -> Path | None:
        codigo = str(codigo or "")
        if not re.fullmatch(r"[0-9A-Z]{1,12}", codigo) or not self.base.is_dir():
            return None
        fin = f"({codigo})"
        for d in self.base.iterdir():
            if d.is_dir() and d.name.endswith(fin):
                return d
        return None

    def leer(self, codigo: str) -> dict | None:
        ruta = self.ruta(codigo)
        return leer_json(ruta / "datos.json") if ruta else None

    def escribir(self, codigo: str, titulo: str, contenido: dict) -> Path:
        """Guarda datos.json y deja la carpeta con el nombre del título (la renombra si cambió)."""
        with candado(f"{self.nombre}:{codigo}"):
            destino = self.base / f"{nombre_valido(titulo)} ({codigo})"
            actual = self.ruta(codigo)
            if actual and actual != destino:
                try:
                    actual.rename(destino)
                except OSError:  # un archivo abierto en Word impide renombrar: se queda con el nombre viejo
                    destino = actual
            destino.mkdir(parents=True, exist_ok=True)
            escribir_json_atomico(destino / "datos.json", contenido)
            return destino

    def leer_json(self, codigo: str, archivo: str, defecto=None):
        ruta = self.ruta(codigo)
        return leer_json(ruta / archivo, defecto) if ruta else defecto

    def escribir_json(self, codigo: str, archivo: str, contenido) -> None:
        ruta = self.ruta(codigo)
        if ruta:
            escribir_json_atomico(ruta / archivo, contenido)

    def listar(self) -> list[tuple[str, dict]]:
        if not self.base.is_dir():
            return []
        salida = []
        for d in self.base.iterdir():
            m = re.search(r"\(([0-9A-Z]{1,12})\)$", d.name)
            if d.is_dir() and m and isinstance(datos := leer_json(d / "datos.json"), dict):
                salida.append((m.group(1), datos))
        return salida

    def borrar(self, codigo: str) -> None:
        if ruta := self.ruta(codigo):
            shutil.rmtree(ruta, ignore_errors=True)
