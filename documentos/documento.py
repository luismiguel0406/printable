"""Lo que un currículum y una carta tienen en común: viven en una carpeta de la PC y en Printable solo queda su cobro."""

from datetime import datetime
from pathlib import Path

from django.apps import apps
from django.http import Http404
from django.utils import timezone

from .carpeta import Coleccion, nuevo_codigo


def _fecha(valor) -> datetime:
    if isinstance(valor, datetime):
        return valor
    try:
        return datetime.fromisoformat(str(valor))
    except ValueError:
        return timezone.now()


class Documento:
    COLECCION: Coleccion
    PROPIOS: dict[str, str] = {}  # campo → su nombre en datos.json, además de los comunes
    PLANTILLA = ""                # la de siempre, si no se elige otra
    COBRO = CAMPO_COBRO = ""      # modelo de sus cobros y el campo donde guardan el código
    NO_ESTA = "Ese documento ya no está en la carpeta de documentos."

    def __init__(self, pk="", datos=None, plantilla=None, usuario=None, creado=None, actualizado=None, importado=False, origen=""):
        self.pk = str(pk or "")
        self.datos = datos if datos is not None else self.datos_vacios()
        self.plantilla = self.PLANTILLA if plantilla is None else plantilla
        self.usuario = getattr(usuario, "username", usuario) or ""
        self.creado = _fecha(creado) if creado else timezone.now()
        self.actualizado = _fecha(actualizado) if actualizado else self.creado
        self.importado, self.origen = bool(importado), origen  # de la carpeta de antes de Printable

    def __eq__(self, otro):
        return isinstance(otro, type(self)) and otro.pk == self.pk

    def __hash__(self):
        return hash(self.pk)

    @staticmethod
    def datos_vacios() -> dict:
        return {}

    @property
    def titulo(self) -> str:
        """El nombre de su carpeta."""
        raise NotImplementedError

    @property
    def carpeta(self) -> Path | None:
        return self.COLECCION.ruta(self.pk) if self.pk else None

    @property
    def original(self) -> Path | None:
        """El archivo importado (copia marcada dentro de su carpeta)."""
        if not (self.importado and self.origen and self.carpeta):
            return None
        ruta = self.carpeta / Path(self.origen.replace("\\", "/")).name
        return ruta if ruta.exists() else None

    # --- cobros (lo único que está en la base de datos) ----------------------------------------------------------
    @classmethod
    def cobros_modelo(cls):
        return apps.get_model(cls.COBRO)

    @classmethod
    def cobros_de(cls, codigos):
        return cls.cobros_modelo().objects.filter(**{f"{cls.CAMPO_COBRO}__in": codigos})

    @property
    def cobros(self):
        return self.cobros_de([self.pk])

    # --- leer y guardar -------------------------------------------------------------------------------------------
    @classmethod
    def _desde(cls, codigo: str, d: dict):
        return cls(pk=codigo, datos=d.get("datos") or None, plantilla=d.get("plantilla"), usuario=d.get("usuario", ""),
                   creado=d.get("creado"), actualizado=d.get("actualizado"), importado=d.get("importado", False),
                   origen=d.get("origen", ""), **{campo: d.get(clave, "") for campo, clave in cls.PROPIOS.items()})

    @classmethod
    def obtener(cls, codigo):
        d = cls.COLECCION.leer(str(codigo or ""))
        return cls._desde(str(codigo), d) if isinstance(d, dict) else None

    @classmethod
    def obtener_o_404(cls, codigo):
        if doc := cls.obtener(codigo):
            return doc
        raise Http404(cls.NO_ESTA)

    @classmethod
    def todos(cls) -> list:
        return sorted((cls._desde(c, d) for c, d in cls.COLECCION.listar()), key=lambda doc: doc.actualizado, reverse=True)

    @classmethod
    def crear(cls, **campos):
        doc = cls(**campos)
        doc.save()
        return doc

    def refresh_from_db(self) -> None:
        """Vuelve a leer lo guardado en la carpeta."""
        if otro := self.obtener(self.pk):
            self.__dict__.update(otro.__dict__)

    def save(self, tocar: bool = True) -> None:
        self.pk = self.pk or nuevo_codigo()
        if tocar:
            self.actualizado = timezone.now()
        self.COLECCION.escribir(self.pk, self.titulo, {
            "codigo": self.pk, **{clave: getattr(self, campo) for campo, clave in self.PROPIOS.items()},
            "plantilla": self.plantilla, "usuario": self.usuario, "creado": self.creado.isoformat(),
            "actualizado": self.actualizado.isoformat(), "importado": self.importado, "origen": self.origen,
            "datos": self.datos,
        })
