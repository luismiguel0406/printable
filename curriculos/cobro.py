"""Cobro del currículum: «Hacer» la primera vez; si otro día cambian los datos, «Actualizar».
La regla de cuándo se cobra es la misma de las cartas y está en documentos/cobro.py."""

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from documentos import cobro as regla
from documentos.cobro import SinPrecio  # noqa: F401

from .almacen import Curriculum
from .models import CobroCurriculum, ConfigCurriculos

SIN_PRECIO = "Falta poner el precio del servicio. Pídele al dueño que lo ponga en Currículums → Precios."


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
    ultimo = regla.vigente(cv) if ultimo is ... else ultimo
    cfg = cfg or ConfigCurriculos.cargar()
    tipo = "actualizar" if ultimo or cv.importado else "hacer"
    return Estado(regla.al_dia(cv, ultimo, huella), tipo, cfg.precio(tipo), ultimo)


def estados(cvs: list[Curriculum]) -> dict[str, Estado]:
    cfg, ultimos = ConfigCurriculos.cargar(), regla.vigentes(Curriculum, cvs)
    return {cv.pk: estado(cv, ultimos.get(cv.pk), cfg) for cv in cvs}


def cobrar(cv: Curriculum, usuario) -> CobroCurriculum | None:
    e = estado(cv)
    return regla.cobrar(cv, e, huella, usuario, SIN_PRECIO, documento=f"Currículum de {cv.cliente}"[:255], tipo=e.tipo)
