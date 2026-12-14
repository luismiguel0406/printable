"""Pantalla «Varias imágenes en hojas»: subir fotos, elegir cuántas por hoja, ver las hojas y mandarlas a Imprimir."""

import io
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from PIL import Image, UnidentifiedImageError

from . import hojas_imagenes as hi
from . import servicios
from .conversion import ArchivoNoValido

CARPETA = "hojas"
MAX_FOTOS = 60
LOTE = re.compile(r"^[0-9a-f]{32}$")
DPI_VISTA, DPI_IMPRESION = 40, 200


def _carpeta(lote: str) -> Path:
    if not LOTE.match(lote or ""):
        raise Http404
    ruta = Path(settings.MEDIA_ROOT) / CARPETA / lote
    if not ruta.is_dir():
        raise Http404
    return ruta


def _fotos(carpeta: Path) -> list[Path]:
    return sorted(p for p in carpeta.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))


def _opciones(datos, total: int):
    try:
        por_hoja = int(datos.get("por_hoja", 4))
    except ValueError:
        por_hoja = 4
    por_hoja = por_hoja if por_hoja in hi.POR_HOJA else 4
    modo = "completa" if datos.get("modo") == "completa" else "llenar"

    def indices(clave):
        return [int(x) for x in (datos.get(clave) or "").split(",") if x.strip().isdigit() and int(x) < total]

    orden = indices("orden")
    orden = list(dict.fromkeys(orden + [i for i in range(total) if i not in orden]))  # todas, sin repetir
    orientacion = datos.get("orientacion") if datos.get("orientacion") in hi.ORIENTACIONES else "auto"
    return por_hoja, modo, orden, set(indices("aparte")), orientacion


def _componer(carpeta: Path, datos, dpi: int):
    fotos = _fotos(carpeta)
    por_hoja, modo, orden, aparte, orientacion = _opciones(datos, len(fotos))
    return hi.componer([(fotos[i], i in aparte) for i in orden], por_hoja, modo, dpi=dpi, orientacion=orientacion), len(fotos)


def hojas(request):
    error = ""
    if request.method == "POST":
        archivos = request.FILES.getlist("fotos")
        if not archivos:
            error = "Elige al menos una foto."
        elif len(archivos) > MAX_FOTOS:
            error = f"Son muchas fotos: el máximo es {MAX_FOTOS} por vez."
        else:
            lote = uuid.uuid4().hex
            carpeta = Path(settings.MEDIA_ROOT) / CARPETA / lote
            carpeta.mkdir(parents=True)
            for i, a in enumerate(archivos):
                try:
                    if a.size > settings.TAMANO_MAXIMO_ARCHIVO:
                        raise ValueError
                    with Image.open(a) as im:
                        im.verify()
                    a.seek(0)
                    with Image.open(a) as im:
                        formato = "PNG" if im.mode in ("RGBA", "LA", "P") else "JPEG"
                        destino = carpeta / f"{i:03d}.{'png' if formato == 'PNG' else 'jpg'}"
                        im.save(destino, formato, **({"quality": 95, "exif": im.info.get("exif", b"")} if formato == "JPEG" else {}))
                except (UnidentifiedImageError, ValueError, OSError, Image.DecompressionBombError):
                    for p in carpeta.iterdir():
                        p.unlink()
                    carpeta.rmdir()
                    error = f"«{a.name}» no es una imagen (JPG o PNG) o es demasiado grande."
                    break
            else:
                return redirect("trabajos:hojas_editar", lote=lote)
    return render(request, "trabajos/hojas.html", {"error": error, "max": MAX_FOTOS})


def editar(request, lote):
    fotos = _fotos(_carpeta(lote))
    return render(request, "trabajos/hojas_editar.html", {
        "lote": lote, "fotos": range(len(fotos)), "total": len(fotos), "opciones_por_hoja": hi.POR_HOJA,
    })


def miniatura(request, lote, n):
    fotos = _fotos(_carpeta(lote))
    if not 0 <= n < len(fotos):
        raise Http404
    with Image.open(fotos[n]) as im:
        from PIL import ImageOps

        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((220, 220))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
    return HttpResponse(buf.getvalue(), content_type="image/jpeg")


def vista(request, lote, n):
    hojas_, _ = _componer(_carpeta(lote), request.GET, DPI_VISTA)
    if not 1 <= n <= len(hojas_):
        raise Http404
    buf = io.BytesIO()
    hojas_[n - 1].save(buf, "JPEG", quality=82)
    r = HttpResponse(buf.getvalue(), content_type="image/jpeg")
    r["Cache-Control"] = "no-store"
    return r


@require_POST
def enviar(request, lote):
    carpeta = _carpeta(lote)
    hojas_, total = _componer(carpeta, request.POST, DPI_IMPRESION)
    destino = Path(settings.MEDIA_ROOT) / "trabajos" / f"{timezone.localdate():%Y/%m}"
    destino.mkdir(parents=True, exist_ok=True)
    pdf = destino / f"hojas-{lote[:8]}.pdf"
    hi.guardar_pdf(hojas_, pdf, DPI_IMPRESION)
    nombre = f"{total} imágenes en hojas ({request.POST.get('por_hoja', 4)} por hoja).pdf"
    try:
        trabajo = servicios.crear_trabajo_desde(pdf, nombre, "subido")
    except ArchivoNoValido as e:
        return render(request, "trabajos/hojas.html", {"error": str(e), "max": MAX_FOTOS})
    return redirect(f"{reverse('trabajos:imprimir')}?trabajo={trabajo.pk}")


@require_POST
def quitar(request, lote):
    """Cancela el armado: borra las fotos subidas y vuelve a Imprimir."""
    carpeta = _carpeta(lote)
    for f in carpeta.iterdir():
        f.unlink()
    carpeta.rmdir()
    return redirect("trabajos:imprimir")
