"""Escáner: Printable escanea con WIA (cualquier escáner instalado en Windows) y cobra por página."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Dispositivo:
    id: str
    nombre: str


def obtener_controlador():
    from django.conf import settings

    if settings.ESCANER_BACKEND == "wia":
        from .wia import Wia

        return Wia()
    from .falso import Falso

    return Falso()
