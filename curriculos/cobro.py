"""Reglas del cobro del servicio: siempre se cobra «Hacer» la primera vez; si otro día cambian los datos, «Actualizar».
Los cambios del mismo día del cobro están incluidos; reimprimir sin cambios no se vuelve a cobrar."""

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from django.utils import timezone

from .almacen import Curriculum
from .models import CobroCurriculum, ConfigCurriculos


def huella(cv: Curriculum) -> str:
    return hashlib.sha256(json.dumps(cv.datos, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass
class Estado:
    al_dia: bool
    tipo: str  # lo que toca cobrar si no está al día
    precio: Decimal
    ultimo: CobroCurriculum | None

    @property
    def nombre(self) -> str:
        return "Hacer currículum" if self.tipo == "hacer" else "Actualizar currículum"


def estado(cv: Curriculum, ultimo=..., cfg=None) -> Estado:
    if ultimo is ...:
        ultimo = cv.cobros.filter(anulada=False).order_by("-fecha", "-pk").first() if cv.pk else None
    cfg = cfg or ConfigCurriculos.cargar()
    tipo = "actualizar" if ultimo or cv.importado else "hacer"
    precio = cfg.precio_actualizar if tipo == "actualizar" else cfg.precio_hacer
    al_dia = bool(ultimo) and (timezone.localdate(ultimo.fecha) == timezone.localdate() or ultimo.huella == huella(cv))
    return Estado(al_dia, tipo, precio, ultimo)


def estados(cvs: list[Curriculum]) -> dict[str, Estado]:
    """El estado de muchos currículums con una sola consulta (para las listas)."""
    cfg = ConfigCurriculos.cargar()
    ultimos = {}
    for c in CobroCurriculum.objects.filter(anulada=False, curriculum_codigo__in=[cv.pk for cv in cvs]).order_by("-fecha", "-pk"):
        ultimos.setdefault(c.curriculum_codigo, c)
    return {cv.pk: estado(cv, ultimos.get(cv.pk), cfg) for cv in cvs}


class SinPrecio(Exception):
    pass


def cobrar(cv: Curriculum, usuario) -> CobroCurriculum | None:
    """Registra el cobro que toque. Devuelve None si ya estaba al día."""
    e = estado(cv)
    if e.al_dia:
        if e.ultimo and e.ultimo.huella != huella(cv):  # cambios del mismo día: quedan cubiertos por ese cobro
            CobroCurriculum.objects.filter(pk=e.ultimo.pk).update(huella=huella(cv))
        return None
    if e.precio <= 0:
        raise SinPrecio("Falta poner el precio del servicio. Pídele al dueño que lo ponga en Currículums → Precios.")
    return CobroCurriculum.objects.create(curriculum_codigo=cv.pk, documento=f"Currículum de {cv.cliente}"[:255], tipo=e.tipo, total=e.precio, huella=huella(cv),
                                          usuario=usuario if getattr(usuario, "is_authenticated", False) else None)
