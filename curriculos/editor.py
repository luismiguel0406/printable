"""El formulario de un currículum: lo que se guarda, lo que se muestra y las plantillas que se pueden elegir."""

from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.validators import validate_image_file_extension
from django.shortcuts import render
from PIL import Image, UnidentifiedImageError

from . import almacen, transcribir
from . import cobro as C
from . import datos as D
from .almacen import Curriculum
from .models import ConfigCurriculos, PlantillaWord
from .plantillas import PLANTILLAS

HABILIDADES_COMUNES = ["Servicio al cliente", "Trabajo en equipo", "Responsable", "Puntual", "Excel", "Word",
                       "Manejo de caja", "Ventas", "Atención telefónica", "Facturación", "Organización", "Comunicación",
                       "Redes sociales", "Aprendizaje rápido"]
FILAS_MINIMAS = {"experiencia": 2, "estudios": 2, "idiomas": 2, "referencias": 2}

# Plantillas de Word que trajo Luis: vienen con Printable y no se pueden borrar desde la pantalla.
CARPETA_WORD = Path(__file__).resolve().parent / "plantillas_word"
WORD_FABRICA = {"word-sencilla": ("Sencilla", "sencilla.docx"), "word-circulo": ("Círculo azul", "circulo.docx"),
                "word-franja": ("Franja azul", "franja.docx")}


def opciones_plantilla() -> dict:
    return {**PLANTILLAS, **{k: n for k, (n, _a) in WORD_FABRICA.items()},
            **{p.clave: p.nombre for p in PlantillaWord.objects.all()}}


def ruta_word(clave: str) -> Path | None:
    if clave in WORD_FABRICA:
        return CARPETA_WORD / WORD_FABRICA[clave][1]
    p = PlantillaWord.objects.filter(pk=clave[5:]).first() if clave.startswith("word-") and clave[5:].isdigit() else None
    return Path(p.archivo.path) if p else None


def plantilla_elegida(post) -> str:
    p = post.get("plantilla", "")
    return p if p in opciones_plantilla() else "clasica"


def _foto_valida(archivo) -> str | None:
    """Devuelve un mensaje de error si la foto no sirve."""
    if archivo.size > 8 * 1024 * 1024:
        return "La foto pesa más de 8 MB."
    try:
        validate_image_file_extension(archivo)
        Image.open(archivo).verify()
        archivo.seek(0)
    except (ValidationError, UnidentifiedImageError, OSError):
        return "La foto no es una imagen válida (usa JPG o PNG)."
    return None


def llenar(cv: Curriculum | None, request) -> Curriculum:
    """Pasa lo escrito en el formulario al currículum (nuevo si no había) y lo guarda, sin la foto."""
    datos = D.limpiar(request.POST)
    cv = cv or Curriculum(usuario=request.user if request.user.is_authenticated else None)
    cv.datos, cv.plantilla = datos, plantilla_elegida(request.POST)
    cv.cliente = datos["nombre"] or cv.cliente or "Sin nombre"
    cv.telefono = datos["telefono"]
    cv.save()
    return cv


def guardar(request, cv: Curriculum | None) -> tuple[Curriculum, str | None]:
    cv, error = llenar(cv, request), None
    if request.POST.get("quitar_foto") and cv.foto:
        cv.quitar_foto()
    if archivo := request.FILES.get("foto"):
        error = _foto_valida(archivo)
        if not error:
            cv.poner_foto(archivo)
    return cv, error


def _filas(datos: dict) -> dict:
    """Las listas con al menos un par de filas vacías para escribir."""
    filas = {}
    for lista, minimo in FILAS_MINIMAS.items():
        actuales = [dict(f) for f in datos.get(lista) or []]
        for f in actuales:
            if "logros" in f:
                f["logros_texto"] = "\n".join(f["logros"])
        filas[lista] = actuales + [{}] * max(minimo - len(actuales), 1)
    return filas


def pantalla(request, cv: Curriculum | None, error=None, status=200):
    datos = cv.datos if cv else D.vacio()
    if request.method == "POST":
        datos = D.limpiar(request.POST)
    return render(request, "curriculos/editor.html", {
        "cv": cv, "d": datos, "filas": _filas(datos), "plantillas": opciones_plantilla(),
        "habilidades_texto": "\n".join(datos.get("habilidades") or []),
        "habilidades_comunes": HABILIDADES_COMUNES,
        **(panel_audios(cv) if cv else {}),
        "ia": panel_ia(cv) if cv else None,
        "cobro": C.estado(cv) if cv else None, "config_cv": ConfigCurriculos.cargar(),
        "plantilla": plantilla_elegida(request.POST) if request.method == "POST" else (cv.plantilla if cv else "clasica"),
        "error": error,
    }, status=status)


def panel_audios(cv) -> dict:
    items = almacen.transcripciones(cv.pk)
    pendientes = [t for t in items if t.estado in ("pendiente", "procesando")]
    audios_ = [t for t in items if t.tipo == "audio"]
    for t in items:
        t.detectado = transcribir.detectar(t.texto) if t.estado == "listo" else None
    hechos = len([t for t in audios_ if t.estado in ("listo", "error")])
    return {"transcripciones": items, "items": items, "pendientes": pendientes,
            "progreso": f"Transcribiendo {hechos + 1} de {len(audios_)}…" if pendientes else ""}


def panel_ia(cv) -> dict:
    from ia import llenar
    from ia.models import ConfigIA

    estado = llenar.estado(cv.pk)
    esperando = bool(estado and estado.get("estado") in ("pendiente", "procesando"))
    secciones = llenar.secciones(cv.datos, estado["propuesta"]) if estado and estado.get("estado") == "listo" else []
    return {"config": ConfigIA.cargar(), "estado": estado, "esperando": esperando, "secciones": secciones,
            "hay_textos": bool(llenar.textos(cv.pk))}
