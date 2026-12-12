"""Datos del gráfico de líneas del historial de ventas por categoría."""

from datetime import timedelta
from decimal import Decimal

from .correo import NOMBRES

RANGOS = {30: "30 días", 90: "3 meses", 365: "12 meses"}


def series(hoy, dias: int) -> dict:
    from trabajos.resumen import resumen_por_dia

    dias = dias if dias in RANGOS else 30
    desde = hoy - timedelta(days=dias - 1)
    por_dia = dict(resumen_por_dia(desde, hoy))
    semanal = dias > 90
    claves = []
    d = desde
    while d <= hoy:
        k = d - timedelta(days=d.weekday()) if semanal else d
        if not claves or claves[-1] != k:
            claves.append(k)
        d += timedelta(days=1)
    datos = {n: {k: Decimal("0") for k in claves} for n in NOMBRES.values()}
    for dia, r in por_dia.items():
        k = dia - timedelta(days=dia.weekday()) if semanal else dia
        for clave, nombre in NOMBRES.items():
            datos[nombre][k] += getattr(r, clave)
    if semanal:  # no empezar con meses vacíos de antes de usar Printable
        primero = next((i for i, k in enumerate(claves) if any(datos[n][k] for n in datos)), len(claves) - 1)
        claves = claves[max(0, primero - 1):]
    salida = {n: [float(v[k]) for k in claves] for n, v in datos.items()}
    salida["Total"] = [round(sum(salida[n][i] for n in NOMBRES.values()), 2) for i in range(len(claves))]
    etiquetas = [(f"sem. {k.day}/{k.month}" if semanal else f"{k.day}/{k.month}") for k in claves]
    return {"etiquetas": etiquetas, "series": salida, "agrupado": "semana" if semanal else "dia"}
