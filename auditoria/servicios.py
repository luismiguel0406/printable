from datetime import datetime, timedelta

from django.db import IntegrityError, transaction

from impresora.models import Impresora

from .eventos import EventoImpresion
from .models import ImpresionFuera, Latido, PeriodoSinVigilancia

HUECO = timedelta(minutes=2)
PREFIJO_SISTEMA = "Printable#"
VIRTUALES = ["printable", "microsoft print to pdf", "microsoft xps document writer", "onenote", "fax", "clawpdf"]


def latir(ahora: datetime, arranque: datetime | None = None) -> PeriodoSinVigilancia | None:
    """Anota que el vigilante está vivo; si llevaba más de 2 min sin latir, registra el hueco.

    arranque: cuándo encendió Windows. Con la PC apagada nadie pudo imprimir, así que el
    hueco solo cuenta desde ese momento.
    """
    latido = Latido.obtener()
    periodo = None
    if latido.ultimo is not None:
        desde = max(latido.ultimo, arranque) if arranque else latido.ultimo
        if ahora - desde > HUECO:
            periodo = PeriodoSinVigilancia.objects.create(inicio=desde, fin=ahora)
    latido.ultimo = ahora
    latido.save(update_fields=["ultimo"])
    return periodo


def _es_virtual(nombre: str) -> bool:
    n = nombre.lower()
    return any(v in n for v in VIRTUALES) or Impresora.objects.filter(nombre_windows=nombre, virtual=True).exists()


def _es_del_sistema(e: EventoImpresion) -> bool:
    """Solo lo que Printable mandó: mismo Trabajo, mismo número de cola y misma impresora."""
    import re

    from trabajos.models import Trabajo

    m = re.match(rf"^{re.escape(PREFIJO_SISTEMA)}(\d+) ", e.documento or "")
    return bool(m) and e.id_cola is not None and Trabajo.objects.filter(
        pk=int(m.group(1)), id_cola=e.id_cola, impresora_cola=e.impresora
    ).exists()


def registrar_eventos(eventos: list[EventoImpresion]) -> list[ImpresionFuera]:
    nuevas = []
    for e in eventos:
        if _es_del_sistema(e) or _es_virtual(e.impresora):
            continue
        if ImpresionFuera.objects.filter(id_registro=e.id_registro).exists():
            continue
        try:
            with transaction.atomic():
                nuevas.append(ImpresionFuera.objects.create(
                    id_registro=e.id_registro, fecha=e.fecha, impresora=e.impresora[:200],
                    documento=e.documento[:500], usuario=e.usuario[:200], paginas=e.paginas,
                ))
        except IntegrityError:
            continue
    return nuevas


def pendientes() -> int:
    """Impresiones fuera del sistema sin revisar. Los periodos sin vigilancia no alertan por sí solos:
    suspender la PC, apagarla con inicio rápido o reiniciar también los producen, y lo que importa
    (si algo se imprimió mientras tanto) ya lo dice el registro de impresión de Windows."""
    from .models import ProgramaFuera

    return ImpresionFuera.objects.filter(revisado=False).count() + ProgramaFuera.objects.filter(revisado=False).count()
