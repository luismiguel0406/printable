"""Cobro de la carta: se cobra la primera vez; reimprimir sin cambios no se cobra; cambios del mismo día van
incluidos; cambios otro día = otro cobro."""

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from django.utils import timezone

from .almacen import Carta
from .models import CobroCarta, ConfigCartas


def huella(c: Carta) -> str:
    return hashlib.sha256(json.dumps([c.tipo, c.plantilla, c.datos], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass
class Estado:
    al_dia: bool
    precio: Decimal
    ultimo: CobroCarta | None


def estado(c: Carta) -> Estado:
    ultimo = c.cobros.filter(anulada=False).order_by("-fecha", "-pk").first() if c.pk else None
    al_dia = bool(ultimo) and (timezone.localdate(ultimo.fecha) == timezone.localdate() or ultimo.huella == huella(c))
    return Estado(al_dia, ConfigCartas.cargar().precio, ultimo)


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
