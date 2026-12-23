"""Los documentos de los clientes (currículums y cartas) viven en una carpeta de la PC, uno por subcarpeta.

Cada subcarpeta se llama «<título> (<CÓDIGO>)» y guarda datos.json; el código no cambia aunque cambie el nombre.
"""

import copy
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


_SIN_LEER = object()
_ruta_guardada = _SIN_LEER  # lo que el dueño eligió (se lee de la base una vez; se olvida al cambiarlo)


def raiz() -> Path:
    global _ruta_guardada
    if _ruta_guardada is _SIN_LEER:
        from .models import ConfigDocumentos

        _ruta_guardada = ConfigDocumentos.objects.filter(pk=1).values_list("ruta", flat=True).first() or ""
    return Path(_ruta_guardada) if _ruta_guardada else Path(settings.CARPETA_DOCUMENTOS)


def olvidar_raiz() -> None:
    global _ruta_guardada
    _ruta_guardada = _SIN_LEER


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
        _leidos.pop(str(Path(ruta)), None)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


_leidos: dict[str, tuple[tuple[int, int, int], object]] = {}  # ruta -> ((mtime, tamaño, archivo), contenido)


def leer_json(ruta: Path, defecto=None):
    """Lee un JSON; si no cambió desde la última vez, no lo vuelve a leer del disco."""
    ruta = Path(ruta)
    try:
        st = ruta.stat()
    except OSError:
        return defecto
    marca = (st.st_mtime_ns, st.st_size, st.st_ino)  # cada guardado es un archivo nuevo: su número cambia aunque la fecha no
    guardado = _leidos.get(str(ruta))
    if guardado and guardado[0] == marca:
        return copy.deepcopy(guardado[1])
    try:
        contenido = json.loads(ruta.read_text("utf-8"))
    except (OSError, ValueError):
        return defecto
    _leidos[str(ruta)] = (marca, contenido)
    return copy.deepcopy(contenido)


class Coleccion:
    """Una carpeta de documentos («Currículums» o «Cartas»)."""

    def __init__(self, nombre: str):
        self.nombre = nombre
        self._indice: dict[str, Path] = {}   # código -> carpeta (se rehace si algo no está donde se esperaba)
        self._indice_de: Path | None = None

    @property
    def base(self) -> Path:
        return raiz() / self.nombre

    def _rehacer_indice(self) -> None:
        base = self.base
        indice = {}
        if base.is_dir():
            for d in base.iterdir():
                m = re.search(r"\(([0-9A-Z]{1,12})\)$", d.name)
                if m and d.is_dir():
                    indice[m.group(1)] = d
        self._indice, self._indice_de = indice, base

    def ruta(self, codigo: str) -> Path | None:
        codigo = str(codigo or "")
        if not re.fullmatch(r"[0-9A-Z]{1,12}", codigo):
            return None
        if self._indice_de != self.base:
            self._rehacer_indice()
        d = self._indice.get(codigo)
        if d is not None and d.is_dir():
            return d
        self._rehacer_indice()  # movida, renombrada o pegada a mano
        return self._indice.get(codigo)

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
            if self._indice_de == self.base:
                self._indice[codigo] = destino
            return destino

    def leer_json(self, codigo: str, archivo: str, defecto=None):
        ruta = self.ruta(codigo)
        return leer_json(ruta / archivo, defecto) if ruta else defecto

    def escribir_json(self, codigo: str, archivo: str, contenido) -> None:
        ruta = self.ruta(codigo)
        if ruta:
            escribir_json_atomico(ruta / archivo, contenido)

    def listar(self) -> list[tuple[str, dict]]:
        self._rehacer_indice()  # una sola pasada por la carpeta; de paso deja el índice al día
        return [(codigo, datos) for codigo, d in self._indice.items()
                if isinstance(datos := leer_json(d / "datos.json"), dict)]

    def borrar(self, codigo: str) -> None:
        if ruta := self.ruta(codigo):
            shutil.rmtree(ruta, ignore_errors=True)
            self._indice.pop(str(codigo), None)
