"""Muro de los logros: logros de juego que da el dueño o el empleado a mano.

Cada logro se gana una vez por día por cliente. Se da al cliente de la consola rentada y, si es de
equipo, también a sus compañeros. El dueño revisa los del día y puede anularlos (se quita el premio).
"""

from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone

from . import fidelidad
from .models import Cliente, LogroDado


class YaLoTiene(Exception):
    pass


class SinCliente(Exception):
    pass


def _hoy(fecha):
    return timezone.localdate(fecha)


def ya_lo_tiene_hoy(logro, cliente, ahora) -> bool:
    inicio = timezone.make_aware(timezone.datetime.combine(_hoy(ahora), timezone.datetime.min.time()))
    return LogroDado.objects.filter(logro=logro, cliente=cliente, anulado=False, fecha__gte=inicio,
                                    fecha__lt=inicio + timezone.timedelta(days=1)).exists()


def dar(logro, alquiler, companeros, usuario, ahora=None, jugador=None) -> list[dict]:
    """Da el logro a un jugador de la consola (el cliente, si no se elige otro) y a los compañeros si es de equipo.
    Devuelve eventos para celebrar."""
    ahora = ahora or timezone.now()
    if alquiler.cliente is None or alquiler.estado != "activo":
        raise SinCliente("Primero pon el cliente en la consola.")
    ganador = jugador or alquiler.cliente
    jugadores = [ganador] + ([c for c in companeros if c.pk != ganador.pk] if logro.equipo else [])
    jugadores = list({c.pk: c for c in jugadores}.values())[:4]
    ya = [c.nombre for c in jugadores if ya_lo_tiene_hoy(logro, c, ahora)]
    if ya:
        raise YaLoTiene(f"{', '.join(ya)} ya ganó «{logro}» hoy.")
    eventos = []
    with transaction.atomic():
        for c in jugadores:
            LogroDado.objects.create(logro=logro, cliente=c, alquiler=alquiler, fecha=ahora,
                                     usuario=usuario if usuario is not None and usuario.is_authenticated else None,
                                     premio_tipo=logro.premio_tipo, premio_minutos=logro.premio_minutos)
            if logro.premio_tipo == "sello":
                fidelidad.acreditar(c, fidelidad.HORA_GRATIS, ahora)
            else:
                Cliente.objects.filter(pk=c.pk).update(regalo_min=F("regalo_min") + logro.premio_minutos)
            eventos.append({"cliente": c.nombre, "titulo": logro.nombre, "texto": f"Premio: {logro.premio_texto.replace(' para cada uno', '')}",
                            "icono": "trofeo", "codigo": f"muro-{logro.pk}"})
    return eventos


def anular(dado, usuario) -> None:
    if dado.anulado:
        return
    with transaction.atomic():
        if dado.premio_tipo == "sello":
            fidelidad.descontar(dado.cliente, fidelidad.HORA_GRATIS)
        else:
            c = Cliente.objects.select_for_update().get(pk=dado.cliente_id)
            c.regalo_min = max(0, c.regalo_min - dado.premio_minutos)
            c.save(update_fields=["regalo_min"])
        dado.anulado = True
        dado.anulado_por = usuario if usuario is not None and usuario.is_authenticated else None
        dado.save(update_fields=["anulado", "anulado_por"])


def dados_hoy():
    hoy = timezone.localdate()
    return [d for d in LogroDado.objects.select_related("logro", "cliente", "usuario", "alquiler__consola")[:300]
            if timezone.localdate(d.fecha) == hoy]


def lideres_del_mes(limite=5):
    hoy = timezone.localdate()
    return (Cliente.objects.annotate(n=Count("logros_muro", filter=Q(logros_muro__anulado=False,
                                                                     logros_muro__fecha__year=hoy.year,
                                                                     logros_muro__fecha__month=hoy.month)))
            .filter(n__gt=0).order_by("-n", "nombre")[:limite])
