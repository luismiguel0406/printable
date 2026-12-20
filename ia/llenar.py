"""«✨ Llenar con IA»: propuesta de Gemini para un currículum, guardada en ia.json dentro de la carpeta del CV.

El empleado pide; el vigilante (que es quien puede leer la clave) la procesa; el empleado escoge qué pasar al
formulario. Nunca se pisa lo que ya está escrito.
"""
import logging
from datetime import timedelta

from django.utils import timezone

from curriculos import almacen
from curriculos import datos as D
from curriculos.almacen import CURRICULOS
from documentos.carpeta import candado

from . import gemini

log = logging.getLogger(__name__)
ARCHIVO = "ia.json"
REINTENTAR_SEGUNDOS = 60
ESCALARES = [("nombre", "Nombre"), ("puesto", "Puesto que busca"), ("telefono", "Teléfono"), ("correo", "Correo"),
             ("direccion", "Dirección"), ("nacimiento", "Nacimiento"), ("perfil", "Perfil")]
LISTAS = [("experiencia", "Experiencia"), ("estudios", "Estudios"), ("idiomas", "Idiomas"), ("referencias", "Referencias")]


def estado(codigo: str) -> dict | None:
    e = CURRICULOS.leer_json(codigo, ARCHIVO)
    return e if isinstance(e, dict) else None


def _escribir(codigo: str, contenido: dict) -> None:
    CURRICULOS.escribir_json(codigo, ARCHIVO, contenido)


def pedir(codigo: str) -> None:
    with candado(f"ia:{codigo}"):
        _escribir(codigo, {"estado": "pendiente", "pedido": timezone.now().isoformat(), "error": "", "reintentar": ""})


def descartar(codigo: str) -> None:
    if (carpeta := CURRICULOS.ruta(codigo)) is not None:
        (carpeta / ARCHIVO).unlink(missing_ok=True)


def pendientes() -> list[str]:
    base = CURRICULOS.base
    if not base.exists():
        return []
    codigos = []
    for archivo in sorted(base.glob(f"*/{ARCHIVO}")):
        codigo = archivo.parent.name.rsplit("(", 1)[-1].rstrip(")").strip()
        e = estado(codigo)
        if e and e.get("estado") in ("pendiente", "procesando"):
            codigos.append(codigo)
    return codigos


def textos(codigo: str) -> str:
    return "\n\n".join(f"[{t.nombre or 'Audio'}]\n{t.texto.strip()}" for t in almacen.transcripciones(codigo)
                       if t.estado == "listo" and t.texto.strip() and t.texto != "(no se escuchó nada)")


def procesar(clave: str, modelo: str) -> int:
    hechos, ahora = 0, timezone.now()
    for codigo in pendientes():
        e = estado(codigo) or {}
        if e.get("reintentar") and e["reintentar"] > ahora.isoformat():
            continue
        cv = almacen.obtener(codigo)
        hechos += 1
        if cv is None:
            continue
        texto = textos(codigo)
        if not texto:
            _escribir(codigo, {**e, "estado": "error", "error": "No hay audios ni textos listos para leer."})
            continue
        _escribir(codigo, {**e, "estado": "procesando"})
        try:
            propuesta = gemini.extraer_curriculum(clave, modelo, texto, cv.datos)
            propuesta = D.limpiar(a_post(propuesta))
            _escribir(codigo, {**e, "estado": "listo", "propuesta": propuesta, "error": "", "reintentar": "",
                               "hecho": timezone.now().isoformat()})
        except gemini.ErrorIA as err:
            if err.reintentable:
                _escribir(codigo, {**e, "estado": "pendiente", "error": str(err)[:300],
                                   "reintentar": (ahora + timedelta(seconds=REINTENTAR_SEGUNDOS)).isoformat()})
            else:
                _escribir(codigo, {**e, "estado": "error", "error": str(err)[:300]})
        except Exception as err:
            log.exception("Error llenando con IA %s", codigo)
            _escribir(codigo, {**e, "estado": "error", "error": f"Error inesperado ({type(err).__name__})."})
    return hechos


# --- lo que el empleado ve y escoge ------------------------------------------------------------------------------
def _clave_fila(fila: dict) -> str:
    partes = [fila.get(k, "") for k in ("puesto", "empresa", "titulo", "institucion", "idioma", "nombre")]
    return "|".join(" ".join(str(p).lower().split()) for p in partes)


def _filas_nuevas(actual: list, propuestas: list) -> list:
    vistas = {_clave_fila(f) for f in actual}
    nuevas = []
    for f in propuestas:
        if (k := _clave_fila(f)) not in vistas and any(f.values()):
            vistas.add(k)
            nuevas.append(f)
    return nuevas


def _habilidades_nuevas(actual: list, propuestas: list) -> list:
    vistas = {h.lower() for h in actual}
    return [h for h in propuestas if h.lower() not in vistas]


def _resumen(f: dict) -> dict:
    principal = f.get("puesto") or f.get("titulo") or f.get("idioma") or f.get("nombre") or ""
    segundo = f.get("empresa") or f.get("institucion") or f.get("nivel") or ""
    return {"principal": principal, "segundo": segundo, "fechas": f.get("fechas", ""),
            "telefono": f.get("telefono", ""), "logros": f.get("logros") or []}


def secciones(actual: dict, propuesta: dict) -> list[dict]:
    """Lo que la IA aporta y no está escrito: campos vacíos que ella llena, filas y habilidades nuevas."""
    out = []
    for clave, nombre in ESCALARES:
        if propuesta.get(clave) and not actual.get(clave):
            out.append({"clave": clave, "nombre": nombre, "valor": propuesta[clave]})
    for clave, nombre in LISTAS:
        if filas := _filas_nuevas(actual.get(clave) or [], propuesta.get(clave) or []):
            out.append({"clave": clave, "nombre": nombre, "filas": filas, "vista": [_resumen(f) for f in filas]})
    if nuevas := _habilidades_nuevas(actual.get("habilidades") or [], propuesta.get("habilidades") or []):
        out.append({"clave": "habilidades", "nombre": "Habilidades", "valores": nuevas})
    return out


def combinar(actual: dict, propuesta: dict, escogidas: set) -> dict:
    r = {k: (list(v) if isinstance(v, list) else v) for k, v in actual.items()}
    for clave, _ in ESCALARES:
        if clave in escogidas and propuesta.get(clave) and not r.get(clave):
            r[clave] = propuesta[clave]
    for clave, _ in LISTAS:
        if clave in escogidas:
            r[clave] = (r.get(clave) or []) + _filas_nuevas(r.get(clave) or [], propuesta.get(clave) or [])
    if "habilidades" in escogidas:
        r["habilidades"] = (r.get("habilidades") or []) + _habilidades_nuevas(r.get("habilidades") or [],
                                                                               propuesta.get("habilidades") or [])
    return r


def a_post(d: dict) -> dict:
    """Un currículum (dict) en la forma del formulario, para pasarlo por datos.limpiar()."""
    post = {k: d.get(k) or "" for k in D.CAMPOS}
    for lista, (prefijo, campos) in D.LISTAS.items():
        for i, fila in enumerate(d.get(lista) or []):
            if not isinstance(fila, dict):
                continue
            for campo in campos:
                valor = fila.get(campo, "")
                post[f"{prefijo}-{i}-{campo}"] = "\n".join(valor) if isinstance(valor, list) else (valor or "")
    post["habilidades"] = "\n".join(str(h) for h in d.get("habilidades") or [])
    return post
