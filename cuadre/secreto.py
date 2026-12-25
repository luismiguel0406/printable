"""La contraseña de aplicación de Gmail, fuera de la base de datos.

La pantalla del dueño (que corre con el usuario de Windows) la deja un instante en un archivo
pendiente; el vigilante (SYSTEM) la mueve a una carpeta que solo SYSTEM y los administradores
pueden abrir, y es el único que la lee para enviar el correo.
"""

from pathlib import Path

from django.conf import settings

from config.protegido import CARPETA, proteger

PENDIENTE = "correo_pendiente.txt"
ARCHIVO = "correo.clave"


def _datos() -> Path:
    return Path(settings.DATOS_DIR)


def _pendiente(nombre: str) -> Path:
    return _datos() / (PENDIENTE if nombre == "correo" else f"{nombre}_pendiente.txt")


def guardar_pendiente(clave: str, nombre: str = "correo") -> None:
    _pendiente(nombre).write_text("".join((clave or "").split()), encoding="utf-8")


def proteger_windows(carpeta: Path) -> None:
    proteger(carpeta)


def asegurar() -> None:
    """Al arrancar el vigilante: si la carpeta quedó abierta (instaladores anteriores a 1.0.85), la vuelve a cerrar."""
    if (_datos() / CARPETA).is_dir():
        proteger_windows(_datos() / CARPETA)


def _marcar_correo(guardada: bool) -> None:
    from .models import ConfigCuadre

    ConfigCuadre.objects.filter(pk=ConfigCuadre.cargar().pk).update(clave_guardada=guardada)


def absorber_pendiente(proteger=proteger_windows, nombre: str = "correo", al_guardar=None) -> bool:
    """Lo llama el vigilante: mueve el secreto pendiente (Gmail, PayPal…) a la carpeta protegida."""
    pendiente = _pendiente(nombre)
    if not pendiente.exists():
        return False
    clave = pendiente.read_text(encoding="utf-8").strip()
    carpeta = _datos() / CARPETA
    carpeta.mkdir(exist_ok=True)
    proteger(carpeta)
    (carpeta / (ARCHIVO if nombre == "correo" else f"{nombre}.clave")).write_text(clave, encoding="utf-8")
    pendiente.unlink()
    (al_guardar or _marcar_correo)(bool(clave))
    return True


def leer(nombre: str = "correo") -> str | None:
    try:
        archivo = ARCHIVO if nombre == "correo" else f"{nombre}.clave"
        return (_datos() / CARPETA / archivo).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None
