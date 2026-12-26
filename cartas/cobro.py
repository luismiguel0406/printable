"""Cobro de la carta: un solo precio. La regla de cuándo se cobra está en documentos/cobro.py."""

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from documentos import cobro as regla
from documentos.cobro import SinPrecio  # noqa: F401

from .almacen import Carta
from .models import CobroCarta, ConfigCartas

SIN_PRECIO = "Falta poner el precio de las cartas. Pídele al dueño que lo ponga en Cartas → Precio."
CAMPOS_NUEVOS = ("rnc", "telefono_empresa")  # vacíos no cuentan: las cartas cobradas antes de existir siguen pagadas


def huella(c: Carta) -> str:
    datos = {k: v for k, v in c.datos.items() if v or k not in CAMPOS_NUEVOS}
    logo = hashlib.sha256(c.logo.read_bytes()).hexdigest() if c.logo else ""
    partes = [c.tipo, c.plantilla, datos] + ([logo] if logo else [])  # sin logo: igual que antes (cobros viejos)
    return hashlib.sha256(json.dumps(partes, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass
class Estado:
    al_dia: bool
    precio: Decimal
    ultimo: CobroCarta | None


def estado(c: Carta, ultimo=..., precio=None) -> Estado:
    ultimo = regla.vigente(c) if ultimo is ... else ultimo
    return Estado(regla.al_dia(c, ultimo, huella), ConfigCartas.cargar().precio if precio is None else precio, ultimo)


def estados(cartas: list[Carta]) -> dict[str, Estado]:
    precio, ultimos = ConfigCartas.cargar().precio, regla.vigentes(Carta, cartas)
    return {c.pk: estado(c, ultimos.get(c.pk), precio) for c in cartas}


def cobrar(c: Carta, usuario) -> CobroCarta | None:
    return regla.cobrar(c, estado(c), huella, usuario, SIN_PRECIO, documento=(c.persona or "Sin nombre")[:255], tipo=c.tipo)
