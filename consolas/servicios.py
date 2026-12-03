import math
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from . import fidelidad, logros
from .models import Alquiler, Consola

BLOQUE = 30
MAXIMO = 720  # 12 horas


def minutos_validos(valor) -> int | None:
    try:
        minutos = int(valor)
    except (TypeError, ValueError):
        return None
    return minutos if 0 < minutos <= MAXIMO and minutos % BLOQUE == 0 else None


def precio_por_minutos(consola: Consola, minutos: int) -> Decimal:
    horas, resto = divmod(minutos, 60)
    return consola.precio_hora * horas + (consola.precio_media_hora if resto else Decimal("0"))


def minutos_pagados(alquiler: Alquiler) -> int:
    """Lo que se cobra: en un alquiler con hora gratis, la primera hora no."""
    return max(0, alquiler.minutos - alquiler.minutos_gratis)


def _cobro(alquiler: Alquiler) -> Decimal:
    pagados = minutos_pagados(alquiler)
    return precio_por_minutos(alquiler.consola, pagados) if pagados else Decimal("0")


def iniciar(consola: Consola, minutos: int, usuario=None, cliente=None, premio: bool = False,
            regalo: bool = False) -> Alquiler | None:
    """None si la consola ya está ocupada. `premio` usa una hora gratis del cliente; `regalo`, 30 min de premio
    de sus logros (SinHoraGratis si no tiene)."""
    ahora = timezone.now()
    gratis = fidelidad.HORA_GRATIS if premio else (logros.PREMIO_MIN if regalo else 0)
    if gratis:
        if cliente is None:
            raise fidelidad.SinHoraGratis("El tiempo gratis necesita un cliente.")
        minutos = max(minutos, gratis)
    try:
        with transaction.atomic():
            if premio:
                fidelidad.usar_hora_gratis(cliente)
            elif regalo:
                fidelidad.usar_regalo(cliente, gratis)
            a = Alquiler(
                consola=consola, inicio=ahora, fin=ahora + timedelta(minutes=minutos), minutos=minutos,
                usuario=usuario if usuario is not None and usuario.is_authenticated else None,
                cliente=cliente, premio=bool(gratis), minutos_gratis=gratis,
            )
            a.total = _cobro(a)
            a.save()
            return a
    except IntegrityError:
        if cliente is not None:
            cliente.refresh_from_db()
        return None


def extender(alquiler: Alquiler, minutos: int) -> None:
    """Suma tiempo y cobro. Si ya venció, el tiempo nuevo cuenta desde ahora."""
    ahora = timezone.now()
    alquiler.fin = max(alquiler.fin, ahora) + timedelta(minutes=minutos)
    alquiler.minutos += minutos
    alquiler.total = _cobro(alquiler)
    alquiler.save(update_fields=["fin", "minutos", "total"])


MINIMO = 30


def restar(alquiler: Alquiler, minutos: int) -> bool:
    """Quita tiempo (y lo que se cobra). No deja el alquiler en menos de 30 minutos: para eso, Terminar."""
    minimo = alquiler.minutos_gratis or MINIMO
    if alquiler.minutos - minutos < minimo:
        return False
    alquiler.fin -= timedelta(minutes=minutos)
    alquiler.minutos -= minutos
    alquiler.total = _cobro(alquiler)
    alquiler.save(update_fields=["fin", "minutos", "total"])
    return True


GRACIA = timedelta(minutes=2)  # terminar dentro de esto no se cobra; también es la tolerancia de cada bloque


def minutos_a_cobrar(transcurrido: timedelta, contratados: int) -> int:
    """Al terminar antes de tiempo: bloques de 30 min hacia arriba, con 2 min de tolerancia, sin pasar de lo contratado."""
    if transcurrido <= GRACIA:
        return 0
    minutos = int(transcurrido.total_seconds() // 60) - int(GRACIA.total_seconds() // 60)  # minutos completos
    bloques = max(1, math.ceil(minutos / BLOQUE))
    return min(bloques * BLOQUE, contratados)


def terminar(alquiler: Alquiler, estado: str = "terminado") -> int:
    """Termina o cancela. Devuelve cuántas tarjetas completó el cliente con este alquiler."""
    ahora = timezone.now()
    campos = ["estado", "terminado_en"]
    if estado == "terminado" and ahora < alquiler.fin:
        # Se cobra solo lo jugado: eso es lo que pasa a «Hoy en caja».
        alquiler.minutos = minutos_a_cobrar(ahora - alquiler.inicio, alquiler.minutos)
        alquiler.total = _cobro(alquiler)
        alquiler.fin = ahora
        campos += ["minutos", "total", "fin"]
    alquiler.estado = estado
    alquiler.terminado_en = ahora
    alquiler.save(update_fields=campos)
    alquiler.logros_nuevos = []
    if alquiler.cliente is None:
        return 0
    if estado == "cancelado":
        fidelidad.descontar(alquiler.cliente, alquiler.acreditado)
        _devolver_gratis(alquiler)
        Alquiler.objects.filter(pk=alquiler.pk).update(acreditado=0)
        alquiler.acreditado = 0
        return 0
    if alquiler.minutos_gratis and alquiler.minutos == 0:  # terminó en los primeros 2 minutos
        _devolver_gratis(alquiler)
        return 0
    completadas = _acreditar(alquiler)
    alquiler.logros_nuevos = logros.evaluar(alquiler.cliente)
    return completadas


def _devolver_gratis(alquiler: Alquiler) -> None:
    if alquiler.minutos_gratis == fidelidad.HORA_GRATIS:
        fidelidad.devolver_hora_gratis(alquiler.cliente)
    elif alquiler.minutos_gratis:
        fidelidad.devolver_regalo(alquiler.cliente, alquiler.minutos_gratis)


def _acreditar(alquiler: Alquiler) -> int:
    pagados = minutos_pagados(alquiler)
    if pagados <= 0 or alquiler.acreditado:
        return 0
    completadas = fidelidad.acreditar(alquiler.cliente, pagados)
    alquiler.acreditado = pagados
    alquiler.save(update_fields=["acreditado"])
    return completadas


def se_puede_asignar(alquiler: Alquiler) -> bool:
    if alquiler.cliente_id is not None:
        return False
    if alquiler.estado == "activo":
        return True
    return alquiler.estado == "terminado" and timezone.localdate(alquiler.terminado_en) == timezone.localdate()


def asignar(alquiler: Alquiler, cliente) -> int | None:
    """Pone el cliente a un alquiler que no lo tenía. None si no se puede; si ya terminó, suma sus horas ahora."""
    with transaction.atomic():
        a = Alquiler.objects.select_for_update().get(pk=alquiler.pk)
        if not se_puede_asignar(a):
            return None
        a.cliente = cliente
        a.save(update_fields=["cliente"])
        alquiler.cliente = cliente
        alquiler.logros_nuevos = []
        if a.estado == "terminado":
            completadas = _acreditar(a)
            alquiler.acreditado = a.acreditado
            alquiler.logros_nuevos = logros.evaluar(cliente)
            return completadas
    return 0
