"""Cobro de la carta: se cobra la primera vez; reimprimir sin cambios no se cobra; cambios del mismo día van
incluidos; cambios otro día = otro cobro."""

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from django.utils import timezone

from .almacen import Carta
from .models import CobroCarta, ConfigCartas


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
    if ultimo is ...:
        ultimo = c.cobros.filter(anulada=False).order_by("-fecha", "-pk").first() if c.pk else None
    al_dia = bool(ultimo) and (timezone.localdate(ultimo.fecha) == timezone.localdate() or ultimo.huella == huella(c))
    return Estado(al_dia, ConfigCartas.cargar().precio if precio is None else precio, ultimo)


def estados(cartas: list[Carta]) -> dict[str, Estado]:
    """El estado de muchas cartas con una sola consulta (para las listas)."""
    precio = ConfigCartas.cargar().precio
    ultimos = {}
    for cobro_ in CobroCarta.objects.filter(anulada=False, carta_codigo__in=[c.pk for c in cartas]).order_by("-fecha", "-pk"):
        ultimos.setdefault(cobro_.carta_codigo, cobro_)
    return {c.pk: estado(c, ultimos.get(c.pk), precio) for c in cartas}


class SinPrecio(Exception):
    pass


def cobrar(c: Carta, usuario) -> CobroCarta | None:
    e = estado(c)
    if e.al_dia:
        if e.ultimo.huella != huella(c):  # cambios del mismo día: quedan cubiertos por ese cobro
            CobroCarta.objects.filter(pk=e.ultimo.pk).update(huella=huella(c))
        return None
    if e.precio <= 0:
        raise SinPrecio("Falta poner el precio de las cartas. Pídele al dueño que lo ponga en Cartas → Precio.")
    return CobroCarta.objects.create(carta_codigo=c.pk, tipo=c.tipo, documento=(c.persona or "Sin nombre")[:255],
                                     total=e.precio, huella=huella(c),
                                     usuario=usuario if getattr(usuario, "is_authenticated", False) else None)
