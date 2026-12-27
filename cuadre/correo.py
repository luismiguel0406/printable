"""Arma y envía el cuadre del día. Lo llama el vigilante cada pocos segundos (tick)."""

import logging
import smtplib
from datetime import datetime, time, timedelta
from decimal import Decimal
from email.message import EmailMessage

from django.db.models import Q, Sum
from django.template.loader import render_to_string
from django.utils import timezone

from . import secreto
from .models import ConfigCuadre

log = logging.getLogger(__name__)
SERVIDOR, PUERTO = "smtp.gmail.com", 465
ESPERA_REINTENTO = timedelta(minutes=15)
MAX_DIAS_ATRASADOS = 3
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
NOMBRES = {"impresiones": "Impresiones", "copias": "Copias", "papeleria": "Papelería", "consolas": "Consolas",
           "monedas": "Monedas de juegos",
           "curriculos": "Currículums", "cartas": "Cartas"}


def fecha_larga(d) -> str:
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def horas(minutos) -> str:
    h, m = divmod(int(minutos or 0), 60)
    return f"{h} h" + (f" {m} min" if m else "") if h else f"{m} min"


def plata(n) -> str:
    return f"RD$ {Decimal(n or 0):,.2f}"


def _rango(dia):
    zona = timezone.get_current_timezone()
    ini = timezone.make_aware(datetime.combine(dia, time.min), zona)
    return ini, ini + timedelta(days=1)


def _por_categoria(dia) -> dict:
    from trabajos.resumen import resumen_por_dia

    filas = dict(resumen_por_dia(dia, dia))
    r = filas.get(dia)
    return {nombre: (getattr(r, clave) if r else Decimal("0")) for clave, nombre in NOMBRES.items()}


def hubo_movimiento(dia) -> bool:
    """Si alguien usó Printable ese día, aunque no cobrara nada: lo anulado, lo cancelado, lo que llegó y no se imprimió
    y lo hecho fuera del sistema cuentan, para que el dueño vea esos RD$ 0.00 y no un «no trabajado»."""
    from auditoria.models import ImpresionFuera, ProgramaFuera
    from cartas.models import CobroCarta
    from consolas.models import Alquiler, LogroDado
    from curriculos.models import CobroCurriculum
    from monedas.models import VentaMoneda
    from papeleria.models import Venta
    from trabajos.models import Bloqueo, Trabajo, VentaCopia

    ini, fin = _rango(dia)
    fechas = {Trabajo: ("creado", "enviado_en", "curriculum_cuando"), Alquiler: ("inicio",)}
    for modelo in (Trabajo, VentaCopia, Venta, Alquiler, VentaMoneda, CobroCurriculum, CobroCarta, ImpresionFuera, ProgramaFuera,
                   Bloqueo, LogroDado):
        en_el_dia = Q()
        for campo in fechas.get(modelo, ("fecha",)):
            en_el_dia |= Q(**{f"{campo}__gte": ini, f"{campo}__lt": fin})
        if modelo.objects.filter(en_el_dia).exists():
            return True
    return False


def _pausas(alquileres) -> str:
    """«3 pausas (45 min)»: mucho tiempo en pausa puede ser juego sin cobrar."""
    lista = list(alquileres)
    n = sum(a.pausas for a in lista)
    tiempo = sum((a.tiempo_pausado for a in lista), timedelta(0))
    return f"{n} pausa{'s' if n != 1 else ''} ({horas(tiempo.total_seconds() // 60)})" if n else ""


def armar(dia) -> dict:
    from auditoria.models import ImpresionFuera
    from cartas.models import CobroCarta
    from consolas.models import Alquiler, LogroDado
    from curriculos.models import CobroCurriculum
    from monedas.models import VentaMoneda
    from papeleria.models import Venta
    from respaldo import tareas as respaldo
    from trabajos.models import Trabajo, VentaCopia

    ini, fin = _rango(dia)
    categorias = _por_categoria(dia)
    total = sum(categorias.values(), Decimal("0"))
    semana = sum(_por_categoria(dia - timedelta(days=7)).values(), Decimal("0"))
    alquileres = Alquiler.objects.exclude(estado="cancelado").filter(inicio__gte=ini, inicio__lt=fin)
    consolas = alquileres.aggregate(m=Sum("minutos"), g=Sum("minutos_gratis"))
    recargas = VentaMoneda.objects.filter(anulada=False, fecha__gte=ini, fecha__lt=fin).aggregate(t=Sum("total"), c=Sum("costo"))
    return {
        "respaldo": respaldo.alerta(), "trabajado": hubo_movimiento(dia),
        "dia": dia, "fecha": fecha_larga(dia), "categorias": categorias, "total": total,
        "semana_pasada": semana, "cambio": round((total - semana) * 100 / semana) if semana else None,
        "horas_consola": horas(consolas["m"]), "horas_gratis": horas(consolas["g"]) if consolas["g"] else "",
        "alquileres": alquileres.count(), "linea_pausas": _pausas(alquileres.filter(pausas__gt=0)),
        "cv_cobrados": CobroCurriculum.objects.filter(anulada=False, fecha__gte=ini, fecha__lt=fin).count(),
        "cv_traidos": Trabajo.objects.filter(curriculum_estado="trajo", curriculum_cuando__gte=ini, curriculum_cuando__lt=fin).count(),
        "ganancia_monedas": (recargas["t"] or Decimal("0")) - (recargas["c"] or Decimal("0")) if recargas["t"] else None,
        "fuera": ImpresionFuera.objects.filter(fecha__gte=ini, fecha__lt=fin).count(),
        "logros_anulados": LogroDado.objects.filter(anulado=True, fecha__gte=ini, fecha__lt=fin).count(),
        "ventas_anuladas": Venta.objects.filter(anulada=True, fecha__gte=ini, fecha__lt=fin).count()
                           + VentaCopia.objects.filter(anulada=True, fecha__gte=ini, fecha__lt=fin).count()
                           + VentaMoneda.objects.filter(anulada=True, fecha__gte=ini, fecha__lt=fin).count()
                           + CobroCurriculum.objects.filter(anulada=True, fecha__gte=ini, fecha__lt=fin).count()
                           + CobroCarta.objects.filter(anulada=True, fecha__gte=ini, fecha__lt=fin).count(),
    }


def _no_trabajado(d: dict) -> tuple[str, str, str]:
    alertas = _alertas(d)
    lineas = [f"Cuadre del {d['fecha']}", "", "No trabajado", "Printable no registró ningún movimiento este día."]
    if alertas:
        lineas += ["", "Para revisar:", *[f"- {a}" for a in alertas]]
    return (f"Cuadre del {d['fecha']}: no trabajado", "\n".join(lineas),
            render_to_string("cuadre/correo.html", {**d, "alertas": alertas}))


def componer(d: dict) -> tuple[str, str, str]:
    if not d["trabajado"]:
        return _no_trabajado(d)
    asunto = f"Cuadre del {d['fecha']}: {plata(d['total'])}"
    lineas = [f"Cuadre del {d['fecha']}", "", *[f"{n}: {plata(v)}" for n, v in d["categorias"].items()],
              f"TOTAL: {plata(d['total'])}", ""]
    if d["cambio"] is not None:
        lineas.append(f"Mismo día la semana pasada: {plata(d['semana_pasada'])} ({d['cambio']:+d}%)")
    lineas.append(f"Consolas: {d['alquileres']} alquiler(es), {d['horas_consola']}"
                  + (f" ({d['horas_gratis']} gratis)" if d["horas_gratis"] else "")
                  + (f", {d['linea_pausas']}" if d.get("linea_pausas") else ""))
    if d.get("ganancia_monedas") is not None:
        lineas.append(f"Ganancia en monedas: {plata(d['ganancia_monedas'])}")
    if linea_cv := _linea_cv(d):
        lineas.append(linea_cv)
    alertas = _alertas(d)
    if alertas:
        lineas += ["", "Para revisar:", *[f"- {a}" for a in alertas]]
    texto = "\n".join(lineas)
    html = render_to_string("cuadre/correo.html", {**d, "alertas": alertas,
                                                  "filas": [(n, plata(v)) for n, v in d["categorias"].items()],
                                                  "total_txt": plata(d["total"]), "ganancia_monedas_txt": plata(d["ganancia_monedas"]) if d.get("ganancia_monedas") is not None else "", "linea_cv": _linea_cv(d), "semana_txt": plata(d["semana_pasada"])})
    return asunto, texto, html


def _alertas(d) -> list[str]:
    a = []
    if d["fuera"]:
        a.append(f"{d['fuera']} impresión(es) fuera del sistema")
    if d["ventas_anuladas"]:
        a.append(f"{d['ventas_anuladas']} venta(s) anulada(s)")
    if d["logros_anulados"]:
        a.append(f"{d['logros_anulados']} logro(s) anulado(s)")
    if d.get("respaldo"):
        a.append(d["respaldo"])
    return a


def _enviar(cfg, clave, asunto, texto, html, smtp) -> None:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = asunto, f"Printable <{cfg.remitente}>", ", ".join(cfg.lista_destinatarios())
    msg.set_content(texto)
    if html:
        msg.add_alternative(html, subtype="html")
    with smtp(SERVIDOR, PUERTO, timeout=30) as s:
        s.login(cfg.remitente, clave)
        s.send_message(msg)


def _error_legible(e: Exception) -> str:
    t = str(e)
    if "Username and Password not accepted" in t or "535" in t:
        return "Gmail rechazó el correo o la contraseña de aplicación. Revisa que sea la de 16 letras. (" + t[:120] + ")"
    if isinstance(e, OSError) and not t:
        return "No hay conexión a internet."
    return t[:300] or e.__class__.__name__


def tick(ahora=None, smtp=smtplib.SMTP_SSL) -> list:
    """Envía la prueba si se pidió y los cuadres que tocan. Devuelve los días enviados."""
    ahora = ahora or timezone.now()
    cfg = ConfigCuadre.cargar()
    clave = secreto.leer()
    listo = bool(clave and cfg.remitente and cfg.lista_destinatarios())
    if cfg.prueba_pedida:
        try:
            if not listo:
                raise ValueError("Falta el Gmail, la contraseña de aplicación o a quién enviar.")
            _enviar(cfg, clave, "Prueba de Printable: el cuadre por correo funciona",
                    "Si te llegó este correo, el cuadre diario está bien configurado.", "", smtp)
            resultado = f"Enviada a {', '.join(cfg.lista_destinatarios())} a las {timezone.localtime(ahora):%I:%M %p}"
        except Exception as e:  # noqa: BLE001
            resultado = "No se pudo enviar: " + _error_legible(e)
        ConfigCuadre.objects.filter(pk=cfg.pk).update(prueba_pedida=False, prueba_resultado=resultado[:300])
    if not (cfg.activo and listo):
        return []
    local = timezone.localtime(ahora)
    hoy = local.date()
    objetivo = hoy if local.time() >= cfg.hora else hoy - timedelta(days=1)
    ultimo = cfg.ultimo_dia or hoy - timedelta(days=1)
    desde = max(ultimo + timedelta(days=1), objetivo - timedelta(days=MAX_DIAS_ATRASADOS - 1))
    if desde > objetivo:
        return []
    if cfg.ultimo_error and cfg.ultimo_intento and ahora - cfg.ultimo_intento < ESPERA_REINTENTO:
        return []
    enviados = []
    dia = desde
    while dia <= objetivo:
        try:
            _enviar(cfg, clave, *componer(armar(dia)), smtp)
        except Exception as e:  # noqa: BLE001
            log.warning("No se pudo enviar el cuadre del %s: %s", dia, e)
            ConfigCuadre.objects.filter(pk=cfg.pk).update(ultimo_error=_error_legible(e), ultimo_intento=ahora)
            break
        ConfigCuadre.objects.filter(pk=cfg.pk).update(ultimo_dia=dia, ultimo_envio=ahora, ultimo_error="",
                                                      ultimo_intento=ahora)
        enviados.append(dia)
        dia += timedelta(days=1)
    return enviados


def _linea_cv(d: dict) -> str:
    c, t = d.get("cv_cobrados", 0), d.get("cv_traidos", 0)
    if not (c or t):
        return ""
    return f"Currículums: {c} cobrado{'s' if c != 1 else ''} · {t} traído{'s' if t != 1 else ''} hecho{'s' if t != 1 else ''}"
