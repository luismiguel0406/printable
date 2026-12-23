"""Las cartas viven en la carpeta de documentos: Cartas\\<Tipo> - <Persona> (<CÓDIGO>)\\datos.json.

Las empresas que se autocompletan, en Cartas\\empresas.json. En Printable solo quedan los cobros.
"""

from datetime import datetime
from pathlib import Path

from django.http import Http404
from django.utils import timezone

from documentos.carpeta import Coleccion, candado, escribir_json_atomico, leer_json, nombre_valido, nuevo_codigo

from .tipos import TIPOS

CARTAS = Coleccion("Cartas")


def _fecha(valor) -> datetime:
    if isinstance(valor, datetime):
        return valor
    try:
        return datetime.fromisoformat(str(valor))
    except ValueError:
        return timezone.now()


class Carta:
    def __init__(self, pk="", tipo="trabajo", persona="", empresa="", datos=None, plantilla="fabrica", usuario=None,
                 creado=None, actualizado=None, importado=False, origen=""):
        self.pk = str(pk or "")
        self.tipo = tipo if tipo in TIPOS else "trabajo"
        self.persona, self.empresa = persona, empresa
        self.datos = datos if datos is not None else {}
        self.plantilla = plantilla
        self.usuario = getattr(usuario, "username", usuario) or ""
        self.creado = _fecha(creado) if creado else timezone.now()
        self.actualizado = _fecha(actualizado) if actualizado else self.creado
        self.importado, self.origen = bool(importado), origen  # de la carpeta de antes de Printable

    def __eq__(self, otro):
        return isinstance(otro, Carta) and otro.pk == self.pk

    def __hash__(self):
        return hash(self.pk)

    def get_tipo_display(self) -> str:
        return TIPOS[self.tipo].nombre

    @property
    def titulo(self) -> str:
        return f"{self.get_tipo_display()} - {self.persona or 'Sin nombre'}"

    @property
    def carpeta(self) -> Path | None:
        return CARTAS.ruta(self.pk) if self.pk else None

    @property
    def cobros(self):
        from .models import CobroCarta

        return CobroCarta.objects.filter(carta_codigo=self.pk)

    def refresh_from_db(self) -> None:
        """Vuelve a leer lo guardado en la carpeta."""
        if otro := obtener(self.pk):
            self.__dict__.update(otro.__dict__)

    @property
    def original(self) -> Path | None:
        if not (self.importado and self.origen and self.carpeta):
            return None
        ruta = self.carpeta / Path(self.origen.replace("\\", "/")).name
        return ruta if ruta.exists() else None

    @property
    def logo(self) -> Path | None:
        ruta = self.carpeta / "logo.png" if self.carpeta else None
        return ruta if ruta and ruta.exists() else None

    def save(self, tocar: bool = True) -> None:
        self.pk = self.pk or nuevo_codigo()
        if tocar:
            self.actualizado = timezone.now()
        CARTAS.escribir(self.pk, self.titulo, {
            "codigo": self.pk, "tipo": self.tipo, "persona": self.persona, "empresa": self.empresa,
            "plantilla": self.plantilla, "usuario": self.usuario, "creado": self.creado.isoformat(),
            "actualizado": self.actualizado.isoformat(), "importado": self.importado, "origen": self.origen,
            "datos": self.datos,
        })


def _desde(codigo: str, d: dict) -> Carta:
    return Carta(pk=codigo, tipo=d.get("tipo", "trabajo"), persona=d.get("persona", ""), empresa=d.get("empresa", ""),
                 datos=d.get("datos") or {}, plantilla=d.get("plantilla", "fabrica"), usuario=d.get("usuario", ""),
                 creado=d.get("creado"), actualizado=d.get("actualizado"), importado=d.get("importado", False),
                 origen=d.get("origen", ""))


def obtener(codigo) -> Carta | None:
    d = CARTAS.leer(str(codigo or ""))
    return _desde(str(codigo), d) if isinstance(d, dict) else None


def obtener_o_404(codigo) -> Carta:
    if c := obtener(codigo):
        return c
    raise Http404("Esa carta ya no está en la carpeta de documentos.")


def todas() -> list[Carta]:
    return sorted((_desde(c, d) for c, d in CARTAS.listar()), key=lambda c: c.actualizado, reverse=True)


def crear(**campos) -> Carta:
    c = Carta(**campos)
    c.save()
    return c


# --- empresas para autocompletar -----------------------------------------------------------------------------------
def _ruta_empresas() -> Path:
    return CARTAS.base / "empresas.json"


def empresas() -> dict:
    datos = leer_json(_ruta_empresas(), {})
    return datos if isinstance(datos, dict) else {}


def empresa(nombre: str) -> dict | None:
    return empresas().get(" ".join((nombre or "").split()).lower())


def recordar_empresa(nombre: str, firmante: str, cargo_firmante: str, ciudad: str, **otros) -> None:
    """otros: rnc y telefono_empresa. Vacíos no borran los que ya se sabían (no todas las cartas los piden)."""
    nombre = " ".join((nombre or "").split())[:120]
    if not nombre:
        return
    with candado("cartas:empresas"):
        todas_ = empresas()
        antes = todas_.get(nombre.lower()) or {}
        todas_[nombre.lower()] = {"nombre": nombre, "firmante": firmante, "cargo_firmante": cargo_firmante, "ciudad": ciudad,
                                   **{k: otros.get(k) or antes.get(k, "") for k in ("rnc", "telefono_empresa")}}
        escribir_json_atomico(_ruta_empresas(), todas_)


def _ruta_logo_empresa(nombre: str) -> Path:
    return CARTAS.base / "logos" / f"{nombre_valido(' '.join((nombre or '').split()).lower())}.png"


def logo_empresa(nombre: str) -> Path | None:
    ruta = _ruta_logo_empresa(nombre)
    return ruta if nombre and ruta.exists() else None


def guardar_logo_empresa(nombre: str, logo: Path) -> None:
    import shutil

    if nombre and logo:
        destino = _ruta_logo_empresa(nombre)
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(logo, destino)


def nombres_empresas() -> list[str]:
    return sorted((e.get("nombre", "") for e in empresas().values()), key=str.lower)[:300]


__all__ = ["Carta", "CARTAS", "nombre_valido"]
