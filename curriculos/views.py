from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_image_file_extension
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from PIL import Image, UnidentifiedImageError

from trabajos import servicios
from trabajos.conversion import ArchivoNoValido

from . import datos as D
from . import pdf
from . import transcribir
from .models import Curriculum, Transcripcion
from .plantillas import PLANTILLAS, render as render_hoja

FILAS_MINIMAS = {"experiencia": 2, "estudios": 2, "idiomas": 2, "referencias": 2}


def lista(request):
    q = request.GET.get("q", "").strip()[:60]
    cvs = Curriculum.objects.all()
    if q:
        cvs = cvs.filter(Q(cliente__icontains=q) | Q(telefono__icontains=q))
    return render(request, "curriculos/lista.html", {"cvs": cvs[:200], "q": q})


def _plantilla(post) -> str:
    p = post.get("plantilla", "")
    return p if p in PLANTILLAS else "clasica"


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


def _guardar(request, cv: Curriculum | None) -> tuple[Curriculum, str | None]:
    datos = D.limpiar(request.POST)
    cv = cv or Curriculum(usuario=request.user if request.user.is_authenticated else None)
    cv.datos, cv.plantilla = datos, _plantilla(request.POST)
    cv.cliente = datos["nombre"] or cv.cliente or "Sin nombre"
    cv.telefono = datos["telefono"]
    error = None
    if request.POST.get("quitar_foto") and cv.foto:
        cv.foto.delete(save=False)
    if archivo := request.FILES.get("foto"):
        error = _foto_valida(archivo)
        if not error:
            if cv.foto:
                cv.foto.delete(save=False)
            cv.foto = archivo
    cv.save()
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


def _editor(request, cv: Curriculum | None, error=None, status=200):
    datos = cv.datos if cv else D.vacio()
    if request.method == "POST":
        datos = D.limpiar(request.POST)
    return render(request, "curriculos/editor.html", {
        "cv": cv, "d": datos, "filas": _filas(datos), "plantillas": PLANTILLAS,
        "habilidades_texto": "\n".join(datos.get("habilidades") or []),
        **(_panel_contexto(cv) if cv else {}),
        "plantilla": _plantilla(request.POST) if request.method == "POST" else (cv.plantilla if cv else "clasica"),
        "error": error,
    }, status=status)


def nuevo(request):
    if request.method != "POST":
        return _editor(request, None)
    cv, error = _guardar(request, None)
    if error:
        return _editor(request, cv, error)
    accion = request.POST.get("accion")
    if accion in ("enviar", "descargar"):
        return (enviar if accion == "enviar" else descargar)(request, cv.pk, ya_guardado=True)
    messages.success(request, f"Currículum de {cv.cliente} guardado.")
    return redirect("curriculos:editar", cv.pk)


def editar(request, pk):
    cv = get_object_or_404(Curriculum, pk=pk)
    if request.method != "POST":
        return _editor(request, cv)
    cv, error = _guardar(request, cv)
    if error:
        return _editor(request, cv, error)
    messages.success(request, f"Currículum de {cv.cliente} guardado.")
    return redirect("curriculos:editar", cv.pk)


@require_POST
def vista(request):
    foto = request.POST.get("foto_url", "")
    if not (foto.startswith("blob:") or foto.startswith("/media/curriculos/fotos/")):
        foto = ""
    html = render_hoja(D.limpiar(request.POST), _plantilla(request.POST), foto_url=foto)
    return HttpResponse(html, content_type="text/html; charset=utf-8")


def _pdf(cv: Curriculum) -> tuple[Path, int]:
    destino = Path(settings.MEDIA_ROOT) / "trabajos" / f"{timezone.localdate():%Y/%m}" / f"curriculum-{cv.pk}-{timezone.now():%H%M%S}.pdf"
    destino.parent.mkdir(parents=True, exist_ok=True)
    foto = Path(cv.foto.path).as_uri() if cv.foto else ""
    paginas = pdf.html_a_pdf(render_hoja(cv.datos, cv.plantilla, foto_url=foto, para_pdf=True), destino)
    return destino, paginas


def _aviso_paginas(request, paginas):
    if paginas > 1:
        messages.warning(request, f"El currículum salió en {paginas} hojas. Acorta algún texto si debe caber en una.")


@require_POST
def enviar(request, pk, ya_guardado=False):
    cv = get_object_or_404(Curriculum, pk=pk)
    if not ya_guardado:
        cv, error = _guardar(request, cv)
        if error:
            return _editor(request, cv, error)
    try:
        ruta, paginas = _pdf(cv)
        trabajo = servicios.crear_trabajo_desde(ruta, f"Currículum {cv.cliente}.pdf", "subido")
    except (pdf.ErrorPDF, ArchivoNoValido) as e:
        messages.error(request, str(e))
        return redirect("curriculos:editar", cv.pk)
    _aviso_paginas(request, paginas)
    return redirect(f"{reverse('trabajos:imprimir')}?trabajo={trabajo.pk}")


@require_POST
def descargar(request, pk, ya_guardado=False):
    cv = get_object_or_404(Curriculum, pk=pk)
    if not ya_guardado:
        cv, error = _guardar(request, cv)
        if error:
            return _editor(request, cv, error)
    try:
        ruta, paginas = _pdf(cv)
    except pdf.ErrorPDF as e:
        messages.error(request, str(e))
        return redirect("curriculos:editar", cv.pk)
    return FileResponse(open(ruta, "rb"), as_attachment=True, filename=f"Currículum {cv.cliente}.pdf",
                        content_type="application/pdf")


# --- Audios y texto de WhatsApp ----------------------------------------------
def _panel_contexto(cv) -> dict:
    items = list(cv.transcripciones.all())
    pendientes = [t for t in items if t.estado in ("pendiente", "procesando")]
    audios_ = [t for t in items if t.tipo == "audio"]
    for t in items:
        t.detectado = transcribir.detectar(t.texto) if t.estado == "listo" else None
    hechos = len([t for t in audios_ if t.estado in ("listo", "error")])
    return {"transcripciones": items, "items": items, "pendientes": pendientes,
            "progreso": f"Transcribiendo {hechos + 1} de {len(audios_)}…" if pendientes else ""}


def _panel(request, cv, errores=None):
    return render(request, "curriculos/_panel_audios.html", {"cv": cv, "errores": errores or [], **_panel_contexto(cv)})


def _recibir(request, cv) -> list[str]:
    import uuid

    errores, orden = [], (cv.transcripciones.order_by("-orden").values_list("orden", flat=True).first() or 0) + 1
    archivos = request.FILES.getlist("audios")[:10]
    for f in archivos:
        ext = Path(f.name).suffix.lower()
        if ext not in transcribir.EXTENSIONES:
            errores.append(f"«{f.name}» no es un audio que Printable pueda escuchar.")
            continue
        if f.size > transcribir.MAX_MB * 1024 * 1024:
            errores.append(f"«{f.name}» pesa más de {transcribir.MAX_MB} MB.")
            continue
        nombre = Path(f.name).name[:100]
        t = Transcripcion(curriculum=cv, nombre=nombre, orden=orden)
        t.archivo.save(f"{uuid.uuid4().hex}_{''.join(c for c in nombre if c.isalnum() or c in '.-') or 'audio'}", f, save=True)
        orden += 1
    texto = (request.POST.get("texto") or "").strip()[:20000]
    if texto:
        Transcripcion.objects.create(curriculum=cv, tipo="texto", nombre="Texto pegado", orden=orden, estado="listo", texto=texto)
    if archivos and len(errores) < len(archivos):
        transcribir.encolar()
    return errores


def audios(request, pk):
    cv = get_object_or_404(Curriculum, pk=pk)
    errores = _recibir(request, cv) if request.method == "POST" else []
    if request.method == "GET" and cv.transcripciones.filter(estado__in=["pendiente", "procesando"]).exists():
        transcribir.encolar()  # por si Printable se reinició a mitad
    return _panel(request, cv, errores)


@require_POST
def audios_nuevo(request):
    cv, _error = _guardar(request, None)
    _recibir(request, cv)
    respuesta = HttpResponse(status=204)
    respuesta["HX-Redirect"] = reverse("curriculos:editar", args=[cv.pk])
    return respuesta


@require_POST
def audio_quitar(request, pk, t):
    item = get_object_or_404(Transcripcion, pk=t, curriculum_id=pk)
    if item.archivo:
        item.archivo.delete(save=False)
    item.delete()
    return _panel(request, item.curriculum)
