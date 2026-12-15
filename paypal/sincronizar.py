"""Guardar y clasificar los cargos de PayPal; la tarea que corre el vigilante."""

import json
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from cuadre import secreto

from . import cliente
from .models import ConfigPayPal, TransaccionPayPal

HORA_DIARIA = time(6, 0)
REINTENTO = timedelta(hours=1)
DIAS_PRUEBA, DIAS_DIARIA = 7, 3


def normalizar(d: dict) -> dict:
    info, pagador = d.get("transaction_info") or {}, d.get("payer_info") or {}
    monto = info.get("transaction_amount") or {}
    nombre = (pagador.get("payer_name") or {}).get("alternate_full_name") or pagador.get("email_address") \
        or (d.get("shipping_info") or {}).get("name") or ""
    articulos = [a.get("item_name", "") for a in (d.get("cart_info") or {}).get("item_details") or []]
    descripcion = " · ".join(x for x in [info.get("transaction_subject"), info.get("transaction_note"), *articulos] if x)
    try:
        valor = Decimal(str(monto.get("value") or "0"))
    except InvalidOperation:
        valor = Decimal("0")
    return {"id_paypal": info.get("transaction_id", ""), "monto": valor, "moneda": monto.get("currency_code", ""),
            "fecha": datetime.strptime(info["transaction_initiation_date"], "%Y-%m-%dT%H:%M:%S%z"),
            "contraparte": nombre[:200], "descripcion": descripcion[:300], "codigo": info.get("transaction_event_code", ""),
            "estado": info.get("transaction_status", "")}


def clasificar(tx: dict, cfg: ConfigPayPal) -> str:
    if tx["monto"] >= 0:
        return ""
    texto = f"{tx['contraparte']} {tx['descripcion']}".lower()
    for plataforma, clave in (("pagostore", cfg.texto_pagostore), ("roblox", cfg.texto_roblox)):
        if clave and clave.strip().lower() in texto:
            return plataforma
    return ""


def guardar(detalles: list[dict], cfg: ConfigPayPal) -> int:
    """Guarda por número de transacción (nunca dobles). Devuelve cuántas nuevas."""
    nuevas = 0
    for d in detalles:
        tx = normalizar(d)
        if not tx["id_paypal"]:
            continue
        existente = TransaccionPayPal.objects.filter(id_paypal=tx["id_paypal"]).first()
        campos = {**tx, "crudo": json.dumps(d, ensure_ascii=False)}
        if existente is None:
            TransaccionPayPal.objects.create(**campos, plataforma=clasificar(tx, cfg))
            nuevas += 1
        else:
            if not existente.plataforma_manual:
                campos["plataforma"] = clasificar(tx, cfg)
            TransaccionPayPal.objects.filter(pk=existente.pk).update(**campos)
    return nuevas


def _traer(cfg, desde, hasta, http):
    detalles = cliente.transacciones(cfg.client_id, secreto.leer("paypal"), desde, hasta, http=http)
    guardar(detalles, cfg)
    return len(detalles)


def tick(ahora=None, http=None, proteger=secreto.proteger_windows) -> None:
    """Lo llama el vigilante en cada vuelta: guarda el Secret pendiente, hace la prueba y la sincronización diaria."""
    cfg = ConfigPayPal.cargar()
    secreto.absorber_pendiente(proteger=proteger, nombre="paypal",
                               al_guardar=lambda ok: ConfigPayPal.objects.filter(pk=cfg.pk).update(secret_guardado=ok))
    cfg.refresh_from_db()
    ahora = timezone.localtime(ahora or timezone.now())
    if cfg.prueba_pedida:
        if not cfg.lista:
            resultado = "Falta el Client ID o el Secret."
        else:
            try:
                n = _traer(cfg, ahora - timedelta(days=DIAS_PRUEBA), ahora, http)
                resultado = f"Conexión correcta: {n} transacciones de los últimos {DIAS_PRUEBA} días."
            except cliente.ErrorPayPal as e:
                resultado = str(e)
        ConfigPayPal.objects.filter(pk=cfg.pk).update(prueba_pedida=False, prueba_resultado=resultado[:300],
                                                      ultima_sincronizacion=ahora)
        return
    if not cfg.lista or ahora.time() < HORA_DIARIA or cfg.ultimo_dia == ahora.date():
        return
    if cfg.ultimo_intento and ahora - cfg.ultimo_intento < REINTENTO:
        return
    inicio = timezone.make_aware(datetime.combine(ahora.date() - timedelta(days=DIAS_DIARIA), time.min), ahora.tzinfo)
    ConfigPayPal.objects.filter(pk=cfg.pk).update(ultimo_intento=ahora)
    try:
        _traer(cfg, inicio, ahora, http)
        ConfigPayPal.objects.filter(pk=cfg.pk).update(ultimo_dia=ahora.date(), ultima_sincronizacion=ahora, ultimo_error="")
    except cliente.ErrorPayPal as e:
        ConfigPayPal.objects.filter(pk=cfg.pk).update(ultimo_error=str(e)[:300])
