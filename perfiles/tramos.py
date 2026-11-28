"""Precios por % de color: cada perfil tiene su tabla Negro y su tabla Color."""

import math
from decimal import Decimal

TRAMOS_INICIALES = {
    "negro": [("Texto B/N", 21, "20"), ("Texto/Foto", 50, "25"), ("Foto grande B/N", 75, "35"), ("Pleno B/N", 100, "40")],
    "color": [("Varias imágenes", 25, "35"), ("Medio color", 50, "45"), ("Semi completo", 80, "60"), ("Completo", 100, "70")],
}


def crear_iniciales(perfil, TramoPrecio=None) -> None:
    if TramoPrecio is None:
        from .models import TramoPrecio
    TramoPrecio.objects.bulk_create([
        TramoPrecio(perfil_id=perfil.pk, tipo=tipo, nombre=n, hasta=h, precio=Decimal(p))
        for tipo, filas in TRAMOS_INICIALES.items() for n, h, p in filas
    ])


def tabla_para(perfil, con_color: bool) -> str:
    return "color" if perfil.color and con_color else "negro"


def tramo_para(perfil, porcentaje: float, con_color: bool):
    """Primer tramo cuyo «hasta» cubre el % de la página (redondeado hacia arriba); si ninguno, el último."""
    tipo = tabla_para(perfil, con_color)
    tramos = list(perfil.tramos.filter(tipo=tipo).order_by("hasta"))
    if not tramos:
        raise KeyError(f"El perfil «{perfil}» no tiene precios de {'color' if tipo == 'color' else 'negro'}. "
                       "Agrégalos en Perfiles → editar el perfil.")
    pct = math.ceil(round(porcentaje, 1) - 1e-9) if porcentaje > 0 else 0
    return next((t for t in tramos if t.hasta >= pct), tramos[-1])
