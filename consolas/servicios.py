import math
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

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


def iniciar(consola: Consola, minutos: int, usuario=None) -> Alquiler | None:
    """None si la consola ya está ocupada."""
    ahora = timezone.now()
    try:
        with transaction.atomic():
            return Alquiler.objects.create(
                consola=consola, inicio=ahora, fin=ahora + timedelta(minutes=minutos), minutos=minutos,
                total=precio_por_minutos(consola, minutos),
                usuario=usuario if usuario is not None and usuario.is_authenticated else None,
            )
    except IntegrityError:
        return None


def extender(alquiler: Alquiler, minutos: int) -> None:
    """Suma tiempo y cobro. Si ya venció, el tiempo nuevo cuenta desde ahora."""
    ahora = timezone.now()
    alquiler.fin = max(alquiler.fin, ahora) + timedelta(minutes=minutos)
    alquiler.minutos += minutos
    alquiler.total = precio_por_minutos(alquiler.consola, alquiler.minutos)
    alquiler.save(update_fields=["fin", "minutos", "total"])


MINIMO = 30


def restar(alquiler: Alquiler, minutos: int) -> bool:
    """Quita tiempo (y lo que se cobra). No deja el alquiler en menos de 30 minutos: para eso, Terminar."""
    if alquiler.minutos - minutos < MINIMO:
        return False
    alquiler.fin -= timedelta(minutes=minutos)
    alquiler.minutos -= minutos
    alquiler.total = precio_por_minutos(alquiler.consola, alquiler.minutos)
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


def terminar(alquiler: Alquiler, estado: str = "terminado") -> None:
    ahora = timezone.now()
    campos = ["estado", "terminado_en"]
    if estado == "terminado" and ahora < alquiler.fin:
        # Se cobra solo lo jugado: eso es lo que pasa a «Hoy en caja».
        alquiler.minutos = minutos_a_cobrar(ahora - alquiler.inicio, alquiler.minutos)
        alquiler.total = precio_por_minutos(alquiler.consola, alquiler.minutos) if alquiler.minutos else Decimal("0")
        alquiler.fin = ahora
        campos += ["minutos", "total", "fin"]
    alquiler.estado = estado
    alquiler.terminado_en = ahora
    alquiler.save(update_fields=campos)
