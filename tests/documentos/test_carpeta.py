import json
from pathlib import Path

import pytest

from documentos import carpeta

pytestmark = pytest.mark.django_db


def test_raiz_por_defecto_y_configurable(settings, tmp_path):
    assert carpeta.raiz() == Path(settings.CARPETA_DOCUMENTOS)
    from documentos.models import ConfigDocumentos
    ConfigDocumentos.objects.update_or_create(pk=1, defaults={"ruta": str(tmp_path / "otra")})
    assert carpeta.raiz() == tmp_path / "otra"


def test_codigo():
    c = carpeta.nuevo_codigo()
    assert len(c) == 6 and c.isalnum() and c.upper() == c
    assert not set(c) & set("01OI")


@pytest.mark.parametrize("texto,nombre", [
    ("Ana Pérez", "Ana Pérez"), ('a/b\\c:d*e?f"g<h>i|j', "a b c d e f g h i j"), ("  punto final. ", "punto final"),
    ("", "Sin nombre"), ("x" * 200, "x" * 80), ("CON", "CON_"),
])
def test_nombre_valido_en_windows(texto, nombre):
    assert carpeta.nombre_valido(texto) == nombre


def test_coleccion_escribe_lee_renombra_y_lista():
    col = carpeta.Coleccion("Cartas")
    ruta = col.escribir("ABC234", "Carta de trabajo - Ana", {"datos": {"nombre": "Ana"}})
    assert ruta.name == "Carta de trabajo - Ana (ABC234)" and ruta.parent == carpeta.raiz() / "Cartas"
    assert json.loads((ruta / "datos.json").read_text("utf-8"))["datos"] == {"nombre": "Ana"}
    (ruta / "carta.pdf").write_bytes(b"pdf")
    nueva = col.escribir("ABC234", "Carta de trabajo - Ana María", {"datos": {"nombre": "Ana María"}})
    assert nueva.name == "Carta de trabajo - Ana María (ABC234)" and not ruta.exists() and (nueva / "carta.pdf").exists()
    assert col.leer("ABC234")["datos"]["nombre"] == "Ana María"
    assert col.leer("ZZZZZZ") is None
    col.escribir("12", "Otra", {"datos": {}})
    assert sorted(c for c, _d in col.listar()) == ["12", "ABC234"]


def test_json_roto_no_tumba_la_lista():
    col = carpeta.Coleccion("Cartas")
    col.escribir("ABC234", "Ana", {"datos": {}})
    mala = carpeta.raiz() / "Cartas" / "Mala (XYZ789)"
    mala.mkdir()
    (mala / "datos.json").write_text("{roto", "utf-8")
    assert [c for c, _d in col.listar()] == ["ABC234"]


def test_archivo_json_aparte():
    col = carpeta.Coleccion("Currículums")
    col.escribir("ABC234", "Ana", {"datos": {}})
    col.escribir_json("ABC234", "audios.json", [{"id": 1}])
    assert col.leer_json("ABC234", "audios.json") == [{"id": 1}]
    assert col.leer_json("ABC234", "nada.json", []) == []
