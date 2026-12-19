"""Lo cobrado hoy, por origen."""

from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone


@dataclass
class Resumen:
    impresiones: Decimal
    copias: Decimal
    papeleria: Decimal
    consolas: Decimal
    monedas: Decimal = Decimal("0")
    curriculos: Decimal = Decimal("0")
    cartas: Decimal = Decimal("0")

    @property
    def total(self) -> Decimal:
        return self.impresiones + self.copias + self.papeleria + self.consolas + self.monedas + self.curriculos + self.cartas


def inicio_de_hoy():
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


def resumen_del_dia() -> Resumen:
    from consolas.models import Alquiler
    from cartas.models import CobroCarta
    from curriculos.models import CobroCurriculum
    from monedas.models import VentaMoneda
    from papeleria.models import Venta

    from .models import Trabajo, VentaCopia

    hoy = inicio_de_hoy()
    suma = lambda qs, campo="total": qs.aggregate(t=Sum(campo))["t"] or Decimal("0")  # noqa: E731
    return Resumen(
        impresiones=suma(Trabajo.objects.filter(estado="impreso", enviado_en__gte=hoy)),
        copias=suma(VentaCopia.objects.filter(anulada=False, fecha__gte=hoy)),
        papeleria=suma(Venta.objects.filter(anulada=False, fecha__gte=hoy)),
        consolas=suma(Alquiler.objects.exclude(estado="cancelado").filter(inicio__gte=hoy)),
        monedas=suma(VentaMoneda.objects.filter(anulada=False, fecha__gte=hoy)),
        curriculos=suma(CobroCurriculum.objects.filter(anulada=False, fecha__gte=hoy)),
        cartas=suma(CobroCarta.objects.filter(anulada=False, fecha__gte=hoy)),
    )


def resumen_por_dia(desde, hasta) -> list[tuple]:
    """[(fecha, Resumen)] de desde a hasta (fechas locales, inclusive), del más reciente al más viejo.

    Mismos criterios que «Hoy en caja»; los días sin ventas no aparecen.
    """
    from collections import defaultdict
    from datetime import datetime, time, timedelta

    from django.db.models.functions import TruncDate

    from cartas.models import CobroCarta
    from consolas.models import Alquiler
    from curriculos.models import CobroCurriculum
    from monedas.models import VentaMoneda
    from papeleria.models import Venta

    from .models import Trabajo, VentaCopia

    zona = timezone.get_current_timezone()
    ini = timezone.make_aware(datetime.combine(desde, time.min), zona)
    fin = timezone.make_aware(datetime.combine(hasta + timedelta(days=1), time.min), zona)
    fuentes = {
        "impresiones": (Trabajo.objects.filter(estado="impreso"), "enviado_en"),
        "copias": (VentaCopia.objects.filter(anulada=False), "fecha"),
        "papeleria": (Venta.objects.filter(anulada=False), "fecha"),
        "consolas": (Alquiler.objects.exclude(estado="cancelado"), "inicio"),
        "monedas": (VentaMoneda.objects.filter(anulada=False), "fecha"),
        "curriculos": (CobroCurriculum.objects.filter(anulada=False), "fecha"),
        "cartas": (CobroCarta.objects.filter(anulada=False), "fecha"),
    }
    dias = defaultdict(lambda: {k: Decimal("0") for k in fuentes})
    for clave, (qs, campo) in fuentes.items():
        filas = (qs.filter(**{f"{campo}__gte": ini, f"{campo}__lt": fin})
                   .annotate(dia=TruncDate(campo, tzinfo=zona)).values("dia").annotate(t=Sum("total")))
        for f in filas:
            dias[f["dia"]][clave] += f["t"] or Decimal("0")
    return [(d, Resumen(**v)) for d, v in sorted(dias.items(), reverse=True) if sum(v.values())]
