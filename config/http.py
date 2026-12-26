"""Llamadas a los servicios de internet (PayPal y Gemini). Sin Django: también las usa el vigilante."""

import json
import urllib.error
import urllib.request


def pedir_json(metodo, url, headers, datos=None, espera=40) -> tuple[int, dict]:
    """Devuelve el código y la respuesta, también cuando el servicio contesta con un error."""
    req = urllib.request.Request(url, data=datos.encode() if isinstance(datos, str) else datos, headers=headers, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            cuerpo = json.loads(e.read() or b"{}")
        except ValueError:
            cuerpo = {}
        return e.code, cuerpo
