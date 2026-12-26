"""Lo que las pantallas de currículums y de cartas hacen igual."""

import shutil
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.html import escape

from curriculos import pdf, word

from . import cobro
from .marca import marcar

MAX_PRECIO = 999999
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


# --- archivos ----------------------------------------------------------------------------------------------------
def archivo(ruta, falta: str, **opciones) -> FileResponse:
    if not ruta:
        raise Http404(falta)
    return FileResponse(open(ruta, "rb"), **opciones)


def original(doc) -> FileResponse:
    """El archivo de antes de Printable (la copia marcada que quedó en su carpeta)."""
    return archivo(doc.original, "Este documento no tiene archivo original.", as_attachment=True,
                   filename=doc.original.name if doc.original else "")


def copia_en_carpeta(doc, ruta: Path, nombre: str) -> None:
    """El último PDF queda también en la carpeta del documento, para abrirlo desde Windows (`nombre` ya viene válido)."""
    if doc.carpeta:
        try:
            shutil.copyfile(ruta, doc.carpeta / f"{nombre}{ruta.suffix}")
        except OSError:  # abierto en el visor de PDF: se queda la copia anterior
            pass


def ruta_pdf_nuevo(prefijo: str, doc) -> Path:
    destino = Path(settings.MEDIA_ROOT) / "trabajos" / f"{timezone.localdate():%Y/%m}" / f"{prefijo}-{doc.pk}-{timezone.now():%H%M%S}.pdf"
    destino.parent.mkdir(parents=True, exist_ok=True)
    return destino


def pdf_desde_word(destino: Path, llenar) -> None:
    """`llenar` escribe el Word en la ruta que recibe; aquí se convierte a PDF."""
    try:
        hecho = word.a_pdf(llenar(destino.with_suffix(".docx")), destino.parent / f"{destino.stem}_pdf")
    except word.ErrorPlantilla as e:
        raise pdf.ErrorPDF(str(e)) from e
    hecho.replace(destino)


# --- vista previa ------------------------------------------------------------------------------------------------
def vista_word(plantilla: Path, contexto: dict, foto: Path | None) -> str:
    try:
        return word.vista_png(plantilla, contexto, foto)
    except word.ErrorPlantilla as e:
        return f'<p style="font:16px sans-serif;padding:2rem;color:#b3261e">{escape(str(e))}</p>'


def vista_previa(html: str, cobrado: bool) -> HttpResponse:
    """Sin cobrar, la vista previa lleva la marca de agua: una captura no le sirve al cliente."""
    return HttpResponse(html if cobrado else marcar(html), content_type="text/html; charset=utf-8")


# --- cobro -------------------------------------------------------------------------------------------------------
def falta_cobro(request, estado, huella: str, que: str, url):
    """None si se puede imprimir o descargar; si no, avisa cuánto falta y vuelve al documento."""
    if estado.al_dia:
        cobro.cubrir_cambios(estado.ultimo, huella)
        return None
    messages.error(request, f"Cobra {que} antes de imprimir o descargar: RD$ {estado.precio:,.2f}.")
    return redirect(*url)


def anular_cobro(request, clase, pk, url: str):
    c = get_object_or_404(clase.cobros_modelo(), pk=pk)
    type(c).objects.filter(pk=c.pk).update(anulada=True)
    messages.info(request, f"Cobro de RD$ {c.total:,.2f} anulado.")
    codigo = getattr(c, clase.CAMPO_COBRO)
    return redirect(url, codigo) if codigo else redirect("trabajos:historial")


def leer_precio(texto) -> Decimal:
    valor = Decimal(texto or "0")
    if not 0 <= valor <= MAX_PRECIO:
        raise InvalidOperation
    return valor


# --- plantillas de Word del dueño ----------------------------------------------------------------------------------
def nombre_plantilla(request) -> str:
    return " ".join((request.POST.get("nombre") or "").split())[:60]


def subir_plantilla(plantilla, docx, prefijo: str, permitidas=word.PERMITIDAS) -> str | None:
    """Guarda la plantilla si el Word sirve; si no, devuelve qué tiene mal."""
    if not docx.name.lower().endswith(".docx") or docx.size > 15 * 1024 * 1024:
        return "La plantilla debe ser un Word .docx de menos de 15 MB."
    plantilla.archivo.save(f"{prefijo}-{timezone.now():%Y%m%d%H%M%S}.docx", docx, save=False)
    error = None
    try:
        if malas := word.validar(Path(plantilla.archivo.path), permitidas):
            error = "Estas marcas no existen: " + ", ".join(f"«{m}»" for m in malas) + ". Revisa cómo están escritas."
    except word.ErrorPlantilla as e:
        error = str(e)
    if error:
        plantilla.archivo.delete(save=False)
    else:
        plantilla.save()
    return error


def borrar_plantilla(request, modelo, pk, clase, url: str):
    """Los documentos que la usaban pasan a la de siempre."""
    p = get_object_or_404(modelo, pk=pk)
    for doc in clase.todos():
        if doc.plantilla == p.clave:
            doc.plantilla = clase.PLANTILLA
            doc.save(tocar=False)
    p.archivo.delete(save=False)
    p.delete()
    messages.info(request, f"Plantilla «{p.nombre}» borrada.")
    return redirect(url)
