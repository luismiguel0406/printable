"""La tarjeta del club en pantalla: cuánto lleva el cliente y cuánto le falta para su hora gratis."""

from . import fidelidad, logros


def progreso(cliente) -> str:
    """«3 de 5 h» (con medias horas: «4 ½ de 5 h»)."""
    horas, resto = divmod(cliente.minutos, 60)
    texto = f"{horas}{' ½' if resto >= 30 else ''}" if horas or resto < 30 else "½"
    return f"{texto} de {fidelidad.meta(cliente.plan) // 60} h"


def casillas(cliente):
    """Casillas de la tarjeta: True llena, «media» medio llena, False vacía."""
    llenas, resto = divmod(cliente.minutos, 60)
    total = fidelidad.meta(cliente.plan) // 60
    return [True] * llenas + (["media"] if resto else []) + [False] * (total - llenas - (1 if resto else 0))


def xp(cliente) -> dict:
    """Barra de progreso «gamer» hacia la próxima hora gratis."""
    meta = fidelidad.meta(cliente.plan)
    faltan = meta - cliente.minutos
    horas, resto = divmod(faltan, 60)
    texto_faltan = (f"{horas} h" if horas else "") + (" " if horas and resto else "") + (f"{resto} min" if resto else "")
    return {
        "pct": round(cliente.minutos * 100 / meta),
        "faltan": texto_faltan,
        "bloques": casillas(cliente),
        "nivel": "BLACK" if cliente.plan == "black" else "CLUB",
        "racha": logros.racha(cliente),
    }
