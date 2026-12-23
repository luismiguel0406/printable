"""Dos guardados seguidos con la misma fecha y tamaño (el reloj de Windows va a saltos) no dejan leer lo viejo."""
import json
import os

from documentos.carpeta import escribir_json_atomico, leer_json


def _igualar_fecha(ruta):
    os.utime(ruta, ns=(1_700_000_000_000_000_000,) * 2)


def test_guardado_en_el_mismo_instante_y_del_mismo_tamano(tmp_path):
    r = tmp_path / "a.json"
    escribir_json_atomico(r, {"n": 1}); _igualar_fecha(r)
    assert leer_json(r) == {"n": 1}
    escribir_json_atomico(r, {"n": 2}); _igualar_fecha(r)
    assert leer_json(r) == {"n": 2}


def test_guardado_por_el_vigilante_en_otro_proceso(tmp_path):
    r, otro = tmp_path / "a.json", tmp_path / "b.json"
    escribir_json_atomico(r, {"n": 1}); _igualar_fecha(r)
    assert leer_json(r) == {"n": 1}
    otro.write_text(json.dumps({"n": 2}, indent=1), "utf-8"); _igualar_fecha(otro)
    os.replace(otro, r)                                     # sin pasar por escribir_json_atomico de este proceso
    assert leer_json(r) == {"n": 2}
