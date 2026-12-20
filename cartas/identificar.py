"""¿Esta carta ya está pagada? Mismo texto ya cobrado, o una carta de Printable cobrada hoy."""

from pathlib import Path

from django.utils import timezone

from curriculos import sello
from curriculos.identificar import huellas_de

from . import almacen
from .almacen import Carta
from .models import CobroCarta, HuellaCarta

ESPACIO = "carta"


def _vigente(c: Carta) -> CobroCarta | None:
    return c.cobros.filter(anulada=False).order_by("-fecha", "-pk").first()


def pagada(ruta_pdf: Path, ruta_original: Path | None = None) -> bool:
    for h in HuellaCarta.objects.filter(huella__in=huellas_de(ruta_pdf)).select_related("cobro"):
        if (h.cobro_id and not h.cobro.anulada) or (h.carta_codigo and CobroCarta.objects.filter(
                carta_codigo=h.carta_codigo, anulada=False).exists()):
            return True
        if h.carta_codigo and (c := almacen.obtener(h.carta_codigo)) and c.importado:
            return True  # importada de antes de Printable, sin cambios
    pk = _referencia(ruta_pdf) or (_referencia(ruta_original) if ruta_original else None)
    carta = almacen.obtener(pk) if pk else None
    ultimo = _vigente(carta) if carta else None
    return bool(ultimo and timezone.localdate(ultimo.fecha) == timezone.localdate())  # cambios del mismo día


def _referencia(ruta: Path) -> str | None:
    import zipfile

    import fitz

    ruta = Path(ruta)
    try:
        if ruta.suffix.lower() in (".docx", ".docm", ".dotx"):
            with zipfile.ZipFile(ruta) as z:
                return sello.leer(z.read("docProps/core.xml").decode("utf-8", "replace"), ESPACIO)
        with fitz.open(ruta) as doc:
            return (sello.leer((doc.metadata or {}).get("keywords", ""), ESPACIO)
                    or sello.leer(" ".join(p.get_text() for p in doc), ESPACIO))
    except Exception:
        return None


def tiene_referencia(ruta_pdf: Path, ruta_original: Path | None = None) -> bool:
    return bool(_referencia(ruta_pdf) or (_referencia(ruta_original) if ruta_original else None))


def registrar(ruta: Path, carta: Carta | None = None, cobro: CobroCarta | None = None) -> None:
    from curriculos import detector, sello

    if not sello.PATRON.sub("", detector.plano(detector.texto(ruta))).strip():
        return  # sin texto (una imagen): una huella vacía haría pasar por pagada cualquier otra imagen
    for h in huellas_de(ruta):
        HuellaCarta.objects.create(huella=h, carta_codigo=carta.pk if carta else "", cobro=cobro)
