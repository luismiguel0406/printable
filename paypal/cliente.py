"""Cliente mínimo de PayPal Transaction Search (Live). `http` se inyecta en las pruebas."""

import base64
import urllib.parse
from datetime import datetime, timedelta

from config.http import pedir_json

API = "https://api-m.paypal.com"
MAX_DIAS = 31


class ErrorPayPal(Exception):
    pass


http_real = pedir_json


def _llamar(http, metodo, url, headers, datos=None):
    try:
        return http(metodo, url, headers, datos)
    except (OSError, ValueError) as e:
        raise ErrorPayPal(f"No se pudo conectar con PayPal ({e}). Revisa el internet de la PC.") from e


def _token(client_id, secret, http):
    basico = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
    status, cuerpo = _llamar(http, "POST", f"{API}/v1/oauth2/token",
                             {"Authorization": f"Basic {basico}", "Content-Type": "application/x-www-form-urlencoded",
                              "Accept": "application/json"}, "grant_type=client_credentials")
    if status != 200 or "access_token" not in cuerpo:
        raise ErrorPayPal("PayPal no aceptó el Client ID o Secret. Cópialos otra vez desde la app Live.")
    return cuerpo["access_token"]


def _fecha(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%S%z")


def transacciones(client_id, secret, desde: datetime, hasta: datetime, http=None) -> list[dict]:
    """Todas las transacciones entre `desde` y `hasta` (partido en tramos de 31 días y recorriendo páginas)."""
    http = http or http_real
    token = _token(client_id, secret, http)
    res, ini = [], desde
    while ini < hasta:
        fin = min(ini + timedelta(days=MAX_DIAS), hasta)
        pagina = total = 1
        while pagina <= total:
            q = urllib.parse.urlencode({"start_date": _fecha(ini), "end_date": _fecha(fin), "fields": "all",
                                        "page_size": 500, "page": pagina})
            status, cuerpo = _llamar(http, "GET", f"{API}/v1/reporting/transactions?{q}",
                                     {"Authorization": f"Bearer {token}", "Accept": "application/json"})
            if status == 403:
                raise ErrorPayPal("PayPal negó el permiso: activa «Transaction Search» en tu app (puede tardar hasta 9 h).")
            if status != 200:
                raise ErrorPayPal(f"PayPal respondió {status}: {cuerpo.get('message') or cuerpo.get('name') or 'error'}")
            res.extend(cuerpo.get("transaction_details") or [])
            total = int(cuerpo.get("total_pages") or 1)
            pagina += 1
        ini = fin
    return res
