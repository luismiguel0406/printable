"""La contraseña de aplicación de Gmail, fuera de la base de datos.

La pantalla del dueño (que corre con el usuario de Windows) la deja un instante en un archivo
pendiente; el vigilante (SYSTEM) la mueve a una carpeta que solo SYSTEM y los administradores
pueden abrir, y es el único que la lee para enviar el correo.
"""

import os
import subprocess
from pathlib import Path

from django.conf import settings

PENDIENTE = "correo_pendiente.txt"
CARPETA = "protegido"
ARCHIVO = "correo.clave"


def _datos() -> Path:
    return Path(settings.DATOS_DIR)


def guardar_pendiente(clave: str) -> None:
    (_datos() / PENDIENTE).write_text("".join((clave or "").split()), encoding="utf-8")


def proteger_windows(carpeta: Path) -> None:
    if os.name != "nt":
        return
    subprocess.run(["icacls", str(carpeta), "/inheritance:r", "/grant:r", "*S-1-5-18:(OI)(CI)F",
                    "*S-1-5-32-544:(OI)(CI)F"], capture_output=True, timeout=30,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def absorber_pendiente(proteger=proteger_windows) -> bool:
    """Lo llama el vigilante: mueve la clave pendiente a la carpeta protegida."""
    from .models import ConfigCuadre

    pendiente = _datos() / PENDIENTE
    if not pendiente.exists():
        return False
    clave = pendiente.read_text(encoding="utf-8").strip()
    carpeta = _datos() / CARPETA
    carpeta.mkdir(exist_ok=True)
    proteger(carpeta)
    (carpeta / ARCHIVO).write_text(clave, encoding="utf-8")
    pendiente.unlink()
    ConfigCuadre.objects.filter(pk=ConfigCuadre.cargar().pk).update(clave_guardada=bool(clave))
    return True


def leer() -> str | None:
    try:
        return (_datos() / CARPETA / ARCHIVO).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None
