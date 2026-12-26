"""¿Hacer o actualizar? Printable lo decide con la referencia del documento, los datos de la persona y el historial.

El empleado no elige ni ve el tipo: solo cobra lo que toca (o nada, si ya está pagado).
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from django.db.models import Q
from django.utils import timezone

from . import detector, sello
from . import almacen
from .almacen import Curriculum
from .models import CobroCurriculum, HuellaDocumento
from .transcribir import detectar

LINEAS_CABECERA = 4


@dataclass
class Resultado:
    tipo: str          # "" = ya pagado (no se cobra) · "hacer" · "actualizar"
    reconocido: bool   # trae referencia o la persona ya está en Printable: no se puede marcar «traído»
    curriculum: Curriculum | None
    telefono: str
    correo: str
    huella: str


def _digitos(tel: str) -> str:
    d = re.sub(r"\D", "", tel or "")
    return d[-10:] if len(d) >= 10 else ""


def huella_texto(texto: str) -> str:
    limpio = sello.PATRON.sub("", detector.plano(texto))
    return hashlib.sha256(limpio.encode()).hexdigest()


def huella_palabras(texto: str) -> str:
    """Las mismas palabras en cualquier orden: Ctrl+P a veces saca el texto de tablas y cuadros en otro orden."""
    palabras = sorted(re.findall(r"[0-9a-zñ@.]+", sello.PATRON.sub("", detector.plano(texto))))
    return "p:" + hashlib.sha256(" ".join(palabras).encode()).hexdigest()


def huella_de(ruta: Path) -> str:
    return huella_texto(detector.texto(ruta))


def huellas_del_texto(texto: str) -> tuple[str, str]:
    return huella_texto(texto), huella_palabras(texto)


def huellas_para_guardar(texto: str) -> tuple[str, ...]:
    """Ninguna si no hay texto (una imagen): una huella vacía haría pasar por pagada cualquier otra imagen."""
    return huellas_del_texto(texto) if sello.PATRON.sub("", detector.plano(texto)).strip() else ()


def registrar(ruta: Path, curriculum: Curriculum | None = None, cobro: CobroCurriculum | None = None) -> None:
    for h in huellas_para_guardar(detector.texto_cv(ruta)):
        HuellaDocumento.objects.create(huella=h, curriculum_codigo=curriculum.pk if curriculum else "", cobro=cobro)


def _cobros_vigentes():
    return CobroCurriculum.objects.filter(anulada=False)


def _pagado(*huellas: str) -> bool:
    for h in HuellaDocumento.objects.filter(huella__in=huellas).select_related("cobro"):
        if h.cobro_id and not h.cobro.anulada:
            return True
        if h.curriculum_codigo and _cobros_vigentes().filter(curriculum_codigo=h.curriculum_codigo).exists():
            return True
        if h.curriculum_codigo and (cv := almacen.obtener(h.curriculum_codigo)) and cv.importado:
            return True  # importado de antes de Printable, sin cambios: solo se cobran las hojas
    return False


def _es_la_persona(datos: dict, plano: str, digitos: set[str], correos: set[str]) -> bool:
    nombre = detector.plano(datos.get("nombre", ""))
    return bool((len(nombre.split()) >= 2 and nombre in plano)
                or (_digitos(datos.get("telefono", "")) and _digitos(datos.get("telefono", "")) in digitos)
                or ((datos.get("correo") or "").strip().lower() and datos["correo"].strip().lower() in correos))


def _buscar_curriculum(telefono: str, correo: str, cabecera: str) -> Curriculum | None:
    for cv in almacen.todos()[:3000]:
        d = cv.datos or {}
        nombre = detector.plano(d.get("nombre", ""))
        if ((telefono and _digitos(d.get("telefono", "")) == telefono)
                or (correo and (d.get("correo") or "").strip().lower() == correo)
                or (len(nombre.split()) >= 2 and re.search(rf"\b{re.escape(nombre)}\b", cabecera))):
            return cv
    return None


def identificar(ruta_pdf: Path, ruta_original: Path | None = None) -> Resultado:
    texto = detector.texto_cv(ruta_pdf)
    plano = detector.plano(texto)
    huella, palabras = huella_texto(texto), huella_palabras(texto)
    hallado = detectar(texto)
    telefono = _digitos(hallado["telefonos"][0]) if hallado["telefonos"] else ""
    correo = hallado["correos"][0] if hallado["correos"] else ""
    cabecera = detector.plano("\n".join([l for l in texto.splitlines() if l.strip()][:LINEAS_CABECERA]))

    ref = sello.leer_archivo(ruta_pdf) or (sello.leer_archivo(ruta_original) if ruta_original else None)
    reconocido = ref is not None
    cv = None
    if ref is not None:
        candidato = almacen.obtener(ref)
        digitos = {_digitos(t) for t in hallado["telefonos"]} - {""}
        if candidato and _es_la_persona(candidato.datos or {}, plano, digitos, set(hallado["correos"])):
            cv = candidato
    if cv is None:
        cv = _buscar_curriculum(telefono, correo, cabecera)

    filtro = Q(pk__in=[])
    if cv:
        filtro |= Q(curriculum_codigo=cv.pk)
    if telefono:
        filtro |= Q(telefono=telefono)
    if correo:
        filtro |= Q(correo=correo)
    ultimo = _cobros_vigentes().filter(filtro).order_by("-fecha", "-pk").first()
    reconocido = reconocido or cv is not None or ultimo is not None

    if _pagado(huella, palabras):
        tipo = ""
    elif ultimo is None:
        tipo = "actualizar" if cv and cv.importado else "hacer"  # los de antes de Printable se hicieron aquí
    elif timezone.localdate(ultimo.fecha) == timezone.localdate():
        tipo = ""  # los cambios del mismo día del cobro van incluidos
    else:
        tipo = "actualizar"
    if tipo == "" and ultimo is None:
        reconocido = True
    return Resultado(tipo, reconocido, cv, telefono, correo, huella)
