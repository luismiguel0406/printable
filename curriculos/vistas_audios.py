"""Audios y texto de WhatsApp, y «Llenar con IA», dentro del editor de currículums."""

from pathlib import Path

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import almacen, transcribir
from . import datos as D
from . import editor as E


def _panel(request, cv, errores=None):
    return render(request, "curriculos/_panel_audios.html", {"cv": cv, "errores": errores or [], **E.panel_audios(cv),
                                                             "parcial": True, "ia": E.panel_ia(cv)})


def _recibir(request, cv) -> list[str]:
    errores = []
    archivos = request.FILES.getlist("audios")[:10]
    for f in archivos:
        ext = Path(f.name).suffix.lower()
        if ext not in transcribir.EXTENSIONES:
            errores.append(f"«{f.name}» no es un audio que Printable pueda escuchar.")
            continue
        if f.size > transcribir.MAX_MB * 1024 * 1024:
            errores.append(f"«{f.name}» pesa más de {transcribir.MAX_MB} MB.")
            continue
        almacen.agregar_audio(cv, f, Path(f.name).name[:100])
    texto = (request.POST.get("texto") or "").strip()[:20000]
    if texto:
        almacen.agregar_texto(cv, texto)
    if archivos and len(errores) < len(archivos):
        transcribir.encolar()
    return errores


def audios(request, pk):
    cv = almacen.obtener_o_404(pk)
    errores = _recibir(request, cv) if request.method == "POST" else []
    if request.method == "GET" and any(t.estado in ("pendiente", "procesando") for t in almacen.transcripciones(cv.pk)):
        transcribir.encolar()  # por si Printable se reinició a mitad
    return _panel(request, cv, errores)


@require_POST
def audios_nuevo(request):
    cv, _error = E.guardar(request, None)
    _recibir(request, cv)
    respuesta = HttpResponse(status=204)
    respuesta["HX-Redirect"] = reverse("curriculos:editar", args=[cv.pk])
    return respuesta


@require_POST
def audio_quitar(request, pk, t):
    cv = almacen.obtener_o_404(pk)
    if not almacen.quitar_transcripcion(cv, t):
        raise Http404("Ese audio ya no está.")
    return _panel(request, cv)


def _panel_ia(request, cv):
    return render(request, "curriculos/_panel_ia.html", {"cv": cv, "ia": E.panel_ia(cv)})


def ia(request, pk):
    """«✨ Llenar con IA»: POST lo pide (lo procesa el vigilante); GET muestra cómo va."""
    from ia import llenar
    from ia.models import ConfigIA

    cv = almacen.obtener_o_404(pk)
    if request.method == "POST" and ConfigIA.cargar().lista and llenar.textos(cv.pk):
        llenar.pedir(cv.pk)
    return _panel_ia(request, cv)


@require_POST
def ia_descartar(request, pk):
    from ia import llenar

    cv = almacen.obtener_o_404(pk)
    llenar.descartar(cv.pk)
    return _panel_ia(request, cv)


@require_POST
def ia_aplicar(request, pk):
    """Guarda lo escrito en el formulario y le suma lo que el empleado escogió de la propuesta."""
    from ia import llenar

    cv = almacen.obtener_o_404(pk)
    cv, error = E.guardar(request, cv)
    if error:
        return E.pantalla(request, cv, error)
    estado = llenar.estado(cv.pk) or {}
    escogidas = set(request.POST.getlist("ia_seccion"))
    if estado.get("estado") == "listo" and escogidas:
        cv.datos = D.limpiar(llenar.a_post(llenar.combinar(cv.datos, estado.get("propuesta") or {}, escogidas)))
        cv.cliente = cv.datos["nombre"] or cv.cliente
        cv.telefono = cv.datos["telefono"]
        cv.save()
        messages.success(request, "Listo: se pasó al currículum lo que escogiste. Revísalo antes de imprimir.")
    llenar.descartar(cv.pk)
    return redirect("curriculos:editar", cv.pk)
