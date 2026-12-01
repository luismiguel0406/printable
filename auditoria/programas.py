"""Programas de escaneo que se abren por fuera de Printable (Epson Scan 2, el de Windows, HP…)."""
import csv
import io
import subprocess
from pathlib import Path

# exe (en minúsculas) → nombre para mostrar
PROGRAMAS = {
    "epsonscan2.exe": "Epson Scan 2",
    "escndv.exe": "Epson Scan",
    "wfs.exe": "Fax y Escáner de Windows",
    "hpscan.exe": "HP Scan",
    "naps2.exe": "NAPS2",
}
ARCHIVO_EXTRA = "programas_escaneo.txt"


def cargar(carpeta_datos: Path | None = None) -> dict[str, str]:
    """Lista fija más los .exe que el dueño agregue en <datos>/programas_escaneo.txt (uno por línea)."""
    programas = dict(PROGRAMAS)
    if carpeta_datos is not None:
        archivo = Path(carpeta_datos) / ARCHIVO_EXTRA
        if archivo.exists():
            for linea in archivo.read_text(encoding="utf-8", errors="ignore").splitlines():
                exe = linea.strip()
                if exe and not exe.startswith("#"):
                    programas.setdefault(exe.lower(), exe)
    return programas


def parsear_tasklist(texto: str) -> list[tuple[str, str]]:
    """`tasklist /V /FO CSV /NH` → [(imagen, usuario)]. Las columnas no dependen del idioma de Windows."""
    return [(fila[0], fila[6]) for fila in csv.reader(io.StringIO(texto)) if len(fila) >= 7]


def listar_procesos_windows() -> list[tuple[str, str]]:
    r = subprocess.run(["tasklist", "/V", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), errors="ignore")
    return parsear_tasklist(r.stdout)


def nuevas_aperturas(procesos, abiertos_antes: set[str], programas: dict[str, str] | None = None):
    """Programas de escaneo que se acaban de abrir (no los que ya seguían abiertos).

    Devuelve ([(nombre, usuario)], abiertos_ahora).
    """
    programas = programas or PROGRAMAS
    nuevas, abiertos = [], set()
    for imagen, usuario in procesos:
        exe = imagen.lower()
        if exe in programas and exe not in abiertos:
            abiertos.add(exe)
            if exe not in abiertos_antes:
                nuevas.append((programas[exe], usuario))
    return nuevas, abiertos
