"""Las cartas viven en la carpeta de documentos: Cartas\\<Tipo> - <Persona> (<CÓDIGO>)\\datos.json.

Las empresas que se autocompletan, en Cartas\\empresas.json. En Printable solo quedan los cobros.
"""

from pathlib import Path

from documentos.carpeta import Coleccion, candado, escribir_json_atomico, leer_json, nombre_valido
from documentos.documento import Documento

from .tipos import TIPOS

CARTAS = Coleccion("Cartas")


class Carta(Documento):
    COLECCION = CARTAS
    PROPIOS = {"tipo": "tipo", "persona": "persona", "empresa": "empresa"}
    PLANTILLA = "fabrica"
    COBRO, CAMPO_COBRO = "cartas.CobroCarta", "carta_codigo"
    NO_ESTA = "Esa carta ya no está en la carpeta de documentos."

    def __init__(self, pk="", tipo="trabajo", persona="", empresa="", **comunes):
        super().__init__(pk, **comunes)
        self.tipo = tipo if tipo in TIPOS else "trabajo"
        self.persona, self.empresa = persona, empresa

    def get_tipo_display(self) -> str:
        return TIPOS[self.tipo].nombre

    @property
    def titulo(self) -> str:
        return f"{self.get_tipo_display()} - {self.persona or 'Sin nombre'}"

    @property
    def logo(self) -> Path | None:
        ruta = self.carpeta / "logo.png" if self.carpeta else None
        return ruta if ruta and ruta.exists() else None


obtener, obtener_o_404 = Carta.obtener, Carta.obtener_o_404
todas, crear = Carta.todos, Carta.crear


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
