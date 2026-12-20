"""«✨ Llenar con IA»: el vigilante le pide a Gemini una propuesta; el empleado escoge qué pasar al formulario."""
from datetime import timedelta

import pytest
from django.utils import timezone

from curriculos import almacen
from curriculos import datos as D
from ia import gemini, llenar


@pytest.fixture
def cv(db):
    c = almacen.crear(cliente="Ana", datos={**D.vacio(), "nombre": "Ana Pérez"})
    almacen.agregar_texto(c, "Me llamo Ana Pérez, trabajé de cajera en La Sirena del 2019 al 2023.")
    return c


PROPUESTA = {**D.vacio(), "nombre": "Ana María Pérez", "telefono": "809-555-1234", "puesto": "Cajera",
             "experiencia": [{"puesto": "Cajera", "empresa": "La Sirena", "fechas": "2019 – 2023", "logros": ["Cuadre diario"]}],
             "habilidades": ["Atención al cliente", "Caja"]}


def test_pedir_deja_la_solicitud_pendiente_y_se_lista(cv):
    assert llenar.estado(cv.pk) is None
    llenar.pedir(cv.pk)
    assert llenar.estado(cv.pk)["estado"] == "pendiente"
    assert llenar.pendientes() == [cv.pk]


def test_textos_junta_solo_lo_listo(cv):
    almacen.cambiar_transcripciones(cv.pk, lambda l: l.append(almacen.Transcripcion(pk=9, estado="pendiente", texto="no")))
    assert llenar.textos(cv.pk) == "[Texto pegado]\nMe llamo Ana Pérez, trabajé de cajera en La Sirena del 2019 al 2023."


def test_procesar_guarda_la_propuesta(cv, monkeypatch):
    vistos = {}

    def falso(clave, modelo, textos, actual, http=None):
        vistos.update(clave=clave, modelo=modelo, textos=textos, actual=actual)
        return PROPUESTA
    monkeypatch.setattr(gemini, "extraer_curriculum", falso)
    llenar.pedir(cv.pk)
    assert llenar.procesar("CLAVE", "gemini-3.5-flash") == 1
    e = llenar.estado(cv.pk)
    assert e["estado"] == "listo" and e["propuesta"]["telefono"] == "809-555-1234"
    assert vistos["clave"] == "CLAVE" and "La Sirena" in vistos["textos"] and vistos["actual"]["nombre"] == "Ana Pérez"
    assert llenar.pendientes() == []


def test_sin_internet_espera_y_reintenta(cv, monkeypatch):
    def falla(*a, **k):
        raise gemini.ErrorIA("No hay conexión con Gemini.", True)
    monkeypatch.setattr(gemini, "extraer_curriculum", falla)
    llenar.pedir(cv.pk)
    llenar.procesar("C", "m")
    e = llenar.estado(cv.pk)
    assert e["estado"] == "pendiente" and "conexión" in e["error"] and e["reintentar"]
    assert llenar.procesar("C", "m") == 0                 # espera el minuto
    llenar._escribir(cv.pk, {**e, "reintentar": (timezone.now() - timedelta(seconds=1)).isoformat()})
    monkeypatch.setattr(gemini, "extraer_curriculum", lambda *a, **k: PROPUESTA)
    assert llenar.procesar("C", "m") == 1 and llenar.estado(cv.pk)["estado"] == "listo"


def test_error_definitivo(cv, monkeypatch):
    def falla(*a, **k):
        raise gemini.ErrorIA("Gemini no pudo procesarlo.", False)
    monkeypatch.setattr(gemini, "extraer_curriculum", falla)
    llenar.pedir(cv.pk)
    llenar.procesar("C", "m")
    assert llenar.estado(cv.pk)["estado"] == "error"


def test_sin_textos_no_llama_a_gemini(db, monkeypatch):
    c = almacen.crear(cliente="X")
    monkeypatch.setattr(gemini, "extraer_curriculum", lambda *a, **k: pytest.fail("no debía llamar"))
    llenar.pedir(c.pk)
    llenar.procesar("C", "m")
    assert llenar.estado(c.pk)["estado"] == "error"


def test_secciones_solo_lo_que_aporta_algo():
    actual = {**D.vacio(), "nombre": "Ana Pérez", "habilidades": ["Caja"]}
    s = {x["clave"]: x for x in llenar.secciones(actual, PROPUESTA)}
    assert set(s) == {"telefono", "puesto", "experiencia", "habilidades"}      # el nombre ya estaba escrito
    assert s["habilidades"]["valores"] == ["Atención al cliente"]                # solo lo nuevo
    assert s["experiencia"]["filas"][0]["empresa"] == "La Sirena"


def test_combinar_no_pisa_lo_escrito_y_no_duplica():
    actual = {**D.vacio(), "nombre": "Ana Pérez", "puesto": "",
              "experiencia": [{"puesto": "Cajera", "empresa": "La Sirena", "fechas": "2019 – 2023", "logros": []}],
              "habilidades": ["Caja"]}
    r = llenar.combinar(actual, PROPUESTA, {"nombre", "puesto", "experiencia", "habilidades"})
    assert r["nombre"] == "Ana Pérez"                       # ya tenía nombre: no se toca
    assert r["puesto"] == "Cajera" and r["telefono"] == ""  # teléfono no se escogió
    assert len(r["experiencia"]) == 1                       # misma empresa y puesto: no se repite
    assert r["habilidades"] == ["Caja", "Atención al cliente"]


def test_a_post_y_limpiar_dan_lo_mismo():
    assert D.limpiar(llenar.a_post(PROPUESTA))["experiencia"][0]["logros"] == ["Cuadre diario"]
    assert D.limpiar(llenar.a_post(PROPUESTA))["habilidades"] == ["Atención al cliente", "Caja"]
