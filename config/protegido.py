"""La carpeta de las claves (Gmail, PayPal, Gemini): solo SYSTEM y los administradores.

Sin Django: la usan el instalador y el vigilante.
"""

import os
import subprocess
from pathlib import Path

CARPETA = "protegido"
SYSTEM, ADMINISTRADORES = "*S-1-5-18", "*S-1-5-32-544"


def comandos_proteger(carpeta: Path) -> list[list[str]]:
    """Rehace los permisos desde cero: quitar solo los heredados dejaba los que el instalador hubiera dado aparte."""
    c = str(carpeta)
    return [
        ["icacls", c, "/setowner", ADMINISTRADORES, "/T", "/C", "/Q"],
        ["icacls", c, "/reset", "/T", "/C", "/Q"],
        ["icacls", c, "/inheritance:r", "/grant:r", f"{SYSTEM}:(OI)(CI)F", f"{ADMINISTRADORES}:(OI)(CI)F"],
    ]


def proteger(carpeta: Path) -> None:
    if os.name != "nt":
        return
    for comando in comandos_proteger(carpeta):
        subprocess.run(comando, capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
