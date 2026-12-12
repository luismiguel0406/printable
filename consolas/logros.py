"""Logros de los clientes de consolas (insignias y premios).

Objetivos: traer clientes nuevos (Recluta) y que vuelvan seguido (Racha, Logro del mes).
Una visita es un día con un alquiler terminado; varios alquileres el mismo día cuentan una vez.
"""

from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from .models import Alquiler, Cliente, Logro

PREMIO_MIN = 30  # Recluta (por cada amigo) y Racha de 4 semanas
DIAS_RECLUTA = 2  # el amigo cuenta cuando vino 2 días distintos
DIAS_MES = 3
HORAS_VICIADO = 3

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


@dataclass(frozen=True)
class Info:
    titulo: str
    pista: str
    icono: str
    premio: int = 0


CATALOGO = {
    "bienvenida": Info("Bienvenida", "Primera visita", "puerta"),
    "recluta": Info("Recluta", "Trae a un amigo nuevo y que vuelva otro día: 30 min gratis por cada uno", "amigos", PREMIO_MIN),
    "recluta_3": Info("Recluta ×3", "Trae 3 amigos que vuelvan", "amigos"),
    "recluta_10": Info("Recluta ×10", "Trae 10 amigos que vuelvan", "amigos"),
    "racha_2": Info("Racha 2 semanas", "Ven 2 semanas seguidas", "fuego"),
    "racha_4": Info("Racha 4 semanas", "Ven 4 semanas seguidas: 30 min gratis", "fuego", PREMIO_MIN),
    "racha_8": Info("Racha 8 semanas", "Ven 8 semanas seguidas", "fuego"),
    "horas_10": Info("Novato", "Juega 10 horas", "mando"),
    "horas_50": Info("Veterano", "Juega 50 horas", "mando"),
    "horas_150": Info("Leyenda", "Juega 150 horas", "corona"),
}
RACHAS = {"racha_2": 2, "racha_4": 4, "racha_8": 8}
HORAS = {"horas_10": 10, "horas_50": 50, "horas_150": 150}
RECLUTAS = {"recluta": 1, "recluta_3": 3, "recluta_10": 10}


def info(codigo: str) -> Info:
    if codigo.startswith("viciado-"):
        return Info("El Viciado del Barrio", f"Juega {HORAS_VICIADO} horas pagadas el mismo día: {PREMIO_MIN} min gratis", "reloj", PREMIO_MIN)
    if codigo.startswith("mes-"):
        anio, mes = int(codigo[4:8]), int(codigo[8:10])
        return Info(f"Fiel de {MESES[mes - 1]}", f"Ven {DIAS_MES} días en {MESES[mes - 1]} {anio}", "calendario")
    return CATALOGO[codigo]


def _alquileres(cliente):
    """Alquileres terminados donde jugó: como cliente principal o como jugador agregado."""
    return (Alquiler.objects.filter(Q(cliente=cliente) | Q(jugadores=cliente), estado="terminado")
            .exclude(minutos=0).distinct())


def dias_de_visita(cliente) -> set:
    return {timezone.localdate(f) for f in _alquileres(cliente).values_list("terminado_en", flat=True) if f}


def racha(cliente, ahora=None, dias=None) -> int:
    """Semanas seguidas (lunes a domingo) con al menos una visita. La semana en curso no rompe la racha."""
    hoy = timezone.localdate(ahora or timezone.now())
    dias = dias_de_visita(cliente) if dias is None else dias
    semanas = {d - timedelta(days=d.weekday()) for d in dias}
    lunes = hoy - timedelta(days=hoy.weekday())
    if lunes not in semanas:
        lunes -= timedelta(weeks=1)
    cuenta = 0
    while lunes in semanas:
        cuenta += 1
        lunes -= timedelta(weeks=1)
    return cuenta


def horas_jugadas(cliente) -> int:
    """Horas pagadas que le tocaron (en grupo, su parte)."""
    total = sum(_alquileres(cliente).values_list("acreditado", flat=True))
    return total // 60


def reclutas_validos(cliente) -> int:
    return Cliente.objects.filter(referido_por=cliente, recluta_pagado=True).count()


def _ganar(cliente, codigo, ahora, eventos, texto=None) -> bool:
    _, nuevo = Logro.objects.get_or_create(cliente=cliente, codigo=codigo, defaults={"fecha": ahora})
    if not nuevo:
        return False
    i = info(codigo)
    if i.premio and codigo != "recluta":  # Recluta paga por cada amigo, aparte
        Cliente.objects.filter(pk=cliente.pk).update(regalo_min=F("regalo_min") + i.premio)
    eventos.append(_evento(cliente, codigo, texto or (f"Premio: {i.premio} min gratis" if i.premio and codigo != "recluta" else i.pista)))
    return True


def _evento(cliente, codigo, texto):
    i = info(codigo)
    return {"cliente": cliente.nombre, "titulo": i.titulo, "texto": texto, "icono": i.icono, "codigo": codigo}


def evaluar(cliente, ahora=None) -> list[dict]:
    """Revisa los logros del cliente (y de quien lo trajo). Devuelve los eventos nuevos para celebrar."""
    ahora = ahora or timezone.now()
    eventos: list[dict] = []
    with transaction.atomic():
        cliente = Cliente.objects.select_for_update().get(pk=cliente.pk)
        dias = dias_de_visita(cliente)
        if dias:
            _ganar(cliente, "bienvenida", ahora, eventos)
        semanas = racha(cliente, ahora, dias)
        for codigo, n in RACHAS.items():
            if semanas >= n:
                _ganar(cliente, codigo, ahora, eventos)
        horas = horas_jugadas(cliente)
        for codigo, n in HORAS.items():
            if horas >= n:
                _ganar(cliente, codigo, ahora, eventos)
        hoy = timezone.localdate(ahora)
        if sum(1 for d in dias if d.year == hoy.year and d.month == hoy.month) >= DIAS_MES:
            _ganar(cliente, f"mes-{hoy:%Y%m}", ahora, eventos)
        pagado_hoy = sum(a.acreditado for a in _alquileres(cliente)
                         if a.terminado_en and timezone.localdate(a.terminado_en) == hoy)
        if pagado_hoy >= HORAS_VICIADO * 60:
            _ganar(cliente, f"viciado-{hoy:%Y%m%d}", ahora, eventos)
        # Recluta: quien lo trajo gana 30 min cuando este cliente vuelve otro día.
        quien = cliente.referido_por
        if quien and not cliente.recluta_pagado and len(dias) >= DIAS_RECLUTA:
            Cliente.objects.filter(pk=cliente.pk).update(recluta_pagado=True)
            Cliente.objects.filter(pk=quien.pk).update(regalo_min=F("regalo_min") + PREMIO_MIN)
            texto = f"Trajo a {cliente.nombre} y volvió: {PREMIO_MIN} min gratis"
            n = reclutas_validos(quien)
            if not _ganar(quien, "recluta", ahora, eventos, texto):
                eventos.append(_evento(quien, "recluta", texto))
            for codigo, minimo in RECLUTAS.items():
                if codigo != "recluta" and n >= minimo:
                    _ganar(quien, codigo, ahora, eventos)
    return eventos


def vitrina(cliente, ahora=None) -> list[dict]:
    """Todas las insignias: ganadas con fecha y bloqueadas con su pista y avance."""
    ahora = ahora or timezone.now()
    ganados = {l.codigo: l.fecha for l in cliente.logros.all()}
    semanas, horas, reclutas = racha(cliente, ahora), horas_jugadas(cliente), reclutas_validos(cliente)
    avance = {**{c: (min(semanas, n), n) for c, n in RACHAS.items()}, **{c: (min(horas, n), n) for c, n in HORAS.items()},
              **{c: (min(reclutas, n), n) for c, n in RECLUTAS.items()}}
    filas = []
    for codigo, i in CATALOGO.items():
        hecho, meta = avance.get(codigo, (0, 0))
        filas.append({"codigo": codigo, "titulo": i.titulo, "pista": i.pista, "icono": i.icono,
                      "ganado": codigo in ganados, "fecha": ganados.get(codigo), "hecho": hecho, "meta": meta})
    viciado = sorted(f for c, f in ganados.items() if c.startswith("viciado-"))
    i = info("viciado-20000101")
    filas.append({"codigo": "viciado", "titulo": i.titulo + (f" ×{len(viciado)}" if len(viciado) > 1 else ""),
                  "pista": i.pista, "icono": i.icono, "ganado": bool(viciado), "fecha": viciado[-1] if viciado else None,
                  "hecho": 0, "meta": 0})
    for codigo, fecha in sorted(ganados.items()):
        if codigo.startswith("mes-"):
            i = info(codigo)
            filas.append({"codigo": codigo, "titulo": i.titulo, "pista": i.pista, "icono": i.icono,
                          "ganado": True, "fecha": fecha, "hecho": 0, "meta": 0})
    return filas


def para_el_muro() -> list[dict]:
    """Los logros automáticos, explicados para los clientes en el muro."""
    hoy = timezone.localdate()
    filas = []
    for codigo in ["recluta", "racha_4", f"viciado-{hoy:%Y%m%d}", "bienvenida", "racha_2", "racha_8",
                   f"mes-{hoy:%Y%m}", "horas_10", "horas_50", "horas_150", "recluta_3", "recluta_10"]:
        i = info(codigo)
        pista = i.pista.split(":")[0]
        filas.append({"titulo": i.titulo, "pista": pista, "icono": i.icono,
                      "premio": f"{i.premio} min gratis" + (" por cada amigo" if codigo == "recluta" else "") if i.premio else "Insignia"})
    return filas
