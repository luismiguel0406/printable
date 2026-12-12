"""Abre el Muro de los logros en la TV (segunda pantalla), a pantalla completa.

Lo usa el acceso directo «Muro en la TV». Si Printable no está corriendo, lo arranca.
La TV se conecta por HDMI a esta PC con la pantalla extendida (Windows + P → Extender).
"""

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

APP = Path(__file__).resolve().parent
NAVEGADORES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


@dataclass(frozen=True)
class Monitor:
    x: int
    y: int
    ancho: int
    alto: int
    principal: bool


def elegir_pantalla(monitores: list[Monitor]) -> Monitor:
    """La TV es la pantalla que no es la principal; si solo hay una, se usa esa."""
    otras = [m for m in monitores if not m.principal]
    return otras[0] if otras else monitores[0]


def buscar_navegador(rutas=NAVEGADORES, existe=os.path.exists) -> str | None:
    return next((r for r in rutas if existe(r)), None)


def argumentos(navegador: str, url: str, pantalla: Monitor, perfil: str) -> list[str]:
    return [
        navegador, f"--app={url}", f"--window-position={pantalla.x},{pantalla.y}",
        f"--window-size={pantalla.ancho},{pantalla.alto}", "--start-fullscreen",
        f"--user-data-dir={perfil}", "--autoplay-policy=no-user-gesture-required",
        "--no-first-run", "--disable-features=Translate", "--disable-session-crashed-bubble",
    ]


def monitores_windows() -> list[Monitor]:
    import ctypes
    from ctypes import wintypes

    class INFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    lista = []
    PROC = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cada(hmon, _hdc, _rect, _dato):
        info = INFO()
        info.cbSize = ctypes.sizeof(INFO)
        ctypes.windll.user32.GetMonitorInfoW(hmon, ctypes.byref(info))
        r = info.rcMonitor
        lista.append(Monitor(r.left, r.top, r.right - r.left, r.bottom - r.top, bool(info.dwFlags & 1)))
        return 1

    ctypes.windll.user32.SetProcessDPIAware()
    ctypes.windll.user32.EnumDisplayMonitors(None, None, PROC(cada), 0)
    return lista or [Monitor(0, 0, 1920, 1080, True)]


def _aviso(texto: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, texto, "Muro en la TV", 0x40)
    except Exception:
        print(texto)


def main() -> int:
    sys.path.insert(0, str(APP))
    from config import servir

    if not servir.servidor_activo():
        subprocess.Popen([sys.executable, str(APP / "lanzador.py")], cwd=str(APP))
        for _ in range(40):
            time.sleep(0.5)
            if servir.servidor_activo():
                break
    navegador = buscar_navegador()
    if navegador is None:
        _aviso("No encontré Microsoft Edge ni Google Chrome en esta PC.")
        return 1
    pantallas = monitores_windows()
    if len(pantallas) < 2:
        _aviso("No veo la TV como segunda pantalla. Conéctala por HDMI y presiona Windows + P → «Extender».\n"
               "Abro el muro en esta pantalla; para salir presiona Alt + F4.")
    datos = Path(os.environ.get("PROGRAMDATA", str(APP))) / "Printable" / "muro-tv"
    datos.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(argumentos(navegador, servir.URL + "consolas/muro/tv/", elegir_pantalla(pantallas), str(datos)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
