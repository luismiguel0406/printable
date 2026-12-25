"""Piezas que ahora comparten varias partes de Printable."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from config import hilos
from config.http import pedir_json


@pytest.fixture
def servicio():
    recibido = {}

    class Atender(BaseHTTPRequestHandler):
        def do_POST(self):
            recibido.update(cuerpo=self.rfile.read(int(self.headers["Content-Length"])).decode(), clave=self.headers["X-Clave"])
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True}).encode())

        def do_GET(self):
            codigo, cuerpo = {"/vacio": (200, b""), "/negado": (403, b'{"error": "clave"}')}.get(self.path, (500, b"<html>caido</html>"))
            self.send_response(codigo)
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), Atender)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}", recibido
    s.shutdown()


def test_pedir_json_manda_y_recibe(servicio):
    url, recibido = servicio
    assert pedir_json("POST", url, {"X-Clave": "abc"}, "hola") == (200, {"ok": True})
    assert recibido == {"cuerpo": "hola", "clave": "abc"}


def test_pedir_json_devuelve_tambien_los_errores(servicio):
    url, _ = servicio
    assert pedir_json("GET", f"{url}/vacio", {}) == (200, {})
    assert pedir_json("GET", f"{url}/negado", {}) == (403, {"error": "clave"})
    assert pedir_json("GET", f"{url}/caido", {}) == (500, {})  # una página de error no es JSON


def test_cada_servicio_espera_lo_suyo(monkeypatch):
    from ia import gemini
    from paypal import cliente

    esperas = []

    def urlopen(req, timeout):
        esperas.append(timeout)
        raise OSError

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    for pedir in (gemini.http_real, cliente.http_real):
        with pytest.raises(OSError):
            pedir("GET", "http://127.0.0.1", {})
    assert esperas == [120, 40]  # Gemini escucha audios largos


def test_un_error_no_detiene_la_tarea(monkeypatch):
    """Si falla un respaldo, el próximo intento tiene que ocurrir igual."""
    veces, listo = [], threading.Event()

    class Fin(BaseException):
        pass

    def tarea():
        veces.append(1)
        if len(veces) == 3:
            listo.set()
        raise ValueError("falló")

    def dormir(cada):
        assert cada == 30
        if listo.is_set():
            raise Fin

    monkeypatch.setattr(hilos.time, "sleep", dormir)
    monkeypatch.setattr("django.db.close_old_connections", lambda: None)
    with pytest.raises(Fin):
        hilos._repetir("prueba", 30, tarea)
    assert len(veces) == 3
