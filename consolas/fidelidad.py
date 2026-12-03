"""Tarjetas de fidelidad de consolas: Club 5+1 para clientes nuevos y Plan Black para frecuentes.

Solo cuentan los minutos cobrados. Al completar la tarjeta el cliente gana 1 hora gratis y lo que
sobre pasa a la tarjeta siguiente. Con 2 tarjetas de Club en 60 días sube a Black (nunca baja).
"""

import re
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Cliente, TarjetaCompletada

METAS = {"club": 300, "black": 240}
TARJETAS_PARA_BLACK = 2
VENTANA_BLACK = timedelta(days=60)
HORA_GRATIS = 60


class SinHoraGratis(Exception):
    pass


class FaltaNombre(Exception):
    pass


class VariosClientes(Exception):
    pass


def meta(plan: str) -> int:
    return METAS[plan]


def normalizar_telefono(texto: str) -> str:
    return re.sub(r"\D", "", texto or "")


def buscar(telefono: str) -> Cliente | None:
    tel = normalizar_telefono(telefono)
    return Cliente.objects.filter(telefono=tel).first() if tel else None


def buscar_o_crear(telefono: str, nombre: str) -> tuple[Cliente, bool]:
    tel = normalizar_telefono(telefono)
    cliente = Cliente.objects.filter(telefono=tel).first() if tel else None
    if cliente:
        return cliente, False
    if not (nombre or "").strip():
        raise FaltaNombre("Cliente nuevo: escribe su nombre.")
    return Cliente.objects.create(telefono=tel, nombre=nombre.strip()[:120]), True


def es_telefono(texto: str) -> bool:
    return bool(re.fullmatch(r"[\d\s()+-]{7,}", (texto or "").strip()))


def coincidencias(texto: str, limite: int = 6):
    """Clientes cuyo nombre (o teléfono, si escriben números) contiene el texto."""
    texto = (texto or "").strip()
    if not texto:
        return Cliente.objects.none()
    if es_telefono(texto):
        return Cliente.objects.filter(telefono__contains=normalizar_telefono(texto))[:limite]
    return Cliente.objects.filter(nombre__icontains=texto)[:limite]


def resolver(cliente_id, texto: str, telefono: str = "") -> tuple[Cliente | None, bool]:
    """El cliente del formulario: el elegido de la lista, o el que se escribió (por nombre o teléfono).
    Si es nuevo se crea con ese nombre (teléfono opcional). (None, False) si no escribieron nada."""
    if cliente_id:
        return Cliente.objects.get(pk=cliente_id), False
    texto = (texto or "").strip()
    if not texto:
        return None, False
    if es_telefono(texto):
        return buscar_o_crear(texto, "")
    iguales = list(Cliente.objects.filter(nombre__iexact=texto)[:2])
    if len(iguales) > 1:
        raise VariosClientes(f"Hay varios clientes «{texto}»: elige el correcto de la lista.")
    if iguales:
        return iguales[0], False
    return buscar_o_crear(telefono, texto)


def acreditar(cliente: Cliente, minutos: int, ahora=None) -> int:
    """Suma minutos cobrados. Devuelve cuántas tarjetas se completaron."""
    if minutos <= 0:
        return 0
    ahora = ahora or timezone.now()
    completadas = 0
    with transaction.atomic():
        c = Cliente.objects.select_for_update().get(pk=cliente.pk)
        c.minutos += minutos
        while c.minutos >= meta(c.plan):
            c.minutos -= meta(c.plan)
            c.gratis += 1
            completadas += 1
            TarjetaCompletada.objects.create(cliente=c, plan=c.plan, fecha=ahora)
            if c.plan == "club" and TarjetaCompletada.objects.filter(
                cliente=c, plan="club", fecha__gte=ahora - VENTANA_BLACK
            ).count() >= TARJETAS_PARA_BLACK:
                c.plan, c.aviso_black = "black", True
        c.save(update_fields=["minutos", "gratis", "plan", "aviso_black"])
    _copiar(c, cliente)
    return completadas


def descontar(cliente: Cliente, minutos: int) -> None:
    """Quita minutos (alquiler cancelado). Si ya se convirtieron en hora gratis, se quita esa hora."""
    if minutos <= 0:
        return
    with transaction.atomic():
        c = Cliente.objects.select_for_update().get(pk=cliente.pk)
        resto = c.minutos - minutos
        while resto < 0 and c.gratis > 0:
            c.gratis -= 1
            resto += meta(c.plan)
            ultima = c.tarjetas.order_by("-fecha", "-pk").first()
            if ultima:
                ultima.delete()
        c.minutos = max(0, resto)
        c.save(update_fields=["minutos", "gratis"])
    _copiar(c, cliente)


def usar_hora_gratis(cliente: Cliente) -> None:
    with transaction.atomic():
        c = Cliente.objects.select_for_update().get(pk=cliente.pk)
        if c.gratis < 1:
            raise SinHoraGratis(f"{c} no tiene horas gratis.")
        c.gratis -= 1
        c.save(update_fields=["gratis"])
    _copiar(c, cliente)


def usar_regalo(cliente: Cliente, minutos: int) -> None:
    with transaction.atomic():
        c = Cliente.objects.select_for_update().get(pk=cliente.pk)
        if c.regalo_min < minutos:
            raise SinHoraGratis(f"{c} no tiene {minutos} min gratis.")
        c.regalo_min -= minutos
        c.save(update_fields=["regalo_min"])
    cliente.regalo_min = c.regalo_min


def devolver_regalo(cliente: Cliente, minutos: int) -> None:
    Cliente.objects.filter(pk=cliente.pk).update(regalo_min=F("regalo_min") + minutos)
    cliente.refresh_from_db()


def devolver_hora_gratis(cliente: Cliente) -> None:
    Cliente.objects.filter(pk=cliente.pk).update(gratis=F("gratis") + 1)
    cliente.refresh_from_db()


def _copiar(origen: Cliente, destino: Cliente) -> None:
    for campo in ("minutos", "gratis", "plan", "aviso_black"):
        setattr(destino, campo, getattr(origen, campo))
