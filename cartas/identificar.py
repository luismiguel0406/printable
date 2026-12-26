"""¿Esta carta ya está pagada? Mismo texto ya cobrado, o una carta de Printable cobrada hoy."""

from pathlib import Path

from django.utils import timezone

from curriculos import detector, sello
from curriculos.identificar import huellas_del_texto, huellas_para_guardar
from documentos.cobro import vigente

from . import almacen
from .almacen import Carta
from .models import CobroCarta, HuellaCarta

ESPACIO = "carta"


def pagada(ruta_pdf: Path, ruta_original: Path | None = None) -> bool:
    for h in HuellaCarta.objects.filter(huella__in=huellas_del_texto(detector.texto(ruta_pdf))).select_related("cobro"):
        if (h.cobro_id and not h.cobro.anulada) or (h.carta_codigo and CobroCarta.objects.filter(
                carta_codigo=h.carta_codigo, anulada=False).exists()):
            return True
        if h.carta_codigo and (c := almacen.obtener(h.carta_codigo)) and c.importado:
            return True  # importada de antes de Printable, sin cambios
    pk = _referencia(ruta_pdf, ruta_original)
    carta = almacen.obtener(pk) if pk else None
    ultimo = vigente(carta) if carta else None
    return bool(ultimo and timezone.localdate(ultimo.fecha) == timezone.localdate())  # cambios del mismo día


def _referencia(ruta_pdf: Path, ruta_original: Path | None = None) -> str | None:
    return sello.leer_archivo(ruta_pdf, ESPACIO) or (sello.leer_archivo(ruta_original, ESPACIO) if ruta_original else None)


def tiene_referencia(ruta_pdf: Path, ruta_original: Path | None = None) -> bool:
    return bool(_referencia(ruta_pdf, ruta_original))


def registrar(ruta: Path, carta: Carta | None = None, cobro: CobroCarta | None = None) -> None:
    for h in huellas_para_guardar(detector.texto(ruta)):
        HuellaCarta.objects.create(huella=h, carta_codigo=carta.pk if carta else "", cobro=cobro)
