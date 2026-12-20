import base64
import json

import pytest

from ia import gemini


class Http:
    """Gemini de mentira: responde lo que se le prepara y anota lo que se le pidió."""

    def __init__(self, *respuestas):
        self.respuestas, self.pedidos = list(respuestas), []

    def __call__(self, metodo, url, headers, datos=None):
        self.pedidos.append((metodo, url, headers, json.loads(datos) if datos else None))
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def texto(t):
    return 200, {"candidates": [{"content": {"parts": [{"text": t}]}}]}


MODELOS = {"models": [
    {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3.5-flash", "supportedGenerationMethods": ["generateContent", "countTokens"]},
    {"name": "models/gemini-3.1-flash-lite", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3.6-flash-preview", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3.1-flash-image", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-embedding-2", "supportedGenerationMethods": ["embedContent"]},
]}


def test_elige_el_flash_vigente_mas_nuevo():
    http = Http((200, MODELOS))
    assert gemini.elegir_modelo("CLAVE", http=http) == "gemini-3.5-flash"
    metodo, url, headers, _ = http.pedidos[0]
    assert metodo == "GET" and "/v1beta/models" in url and headers["x-goog-api-key"] == "CLAVE" and "CLAVE" not in url


def test_sin_flash_estable_usa_el_lite():
    http = Http((200, {"models": [{"name": "models/gemini-3.1-flash-lite", "supportedGenerationMethods": ["generateContent"]}]}))
    assert gemini.elegir_modelo("CLAVE", http=http) == "gemini-3.1-flash-lite"


def test_clave_mala():
    http = Http((400, {"error": {"status": "INVALID_ARGUMENT", "message": "API key not valid. Please pass a valid API key."}}))
    with pytest.raises(gemini.ErrorIA) as e:
        gemini.elegir_modelo("MALA", http=http)
    assert "clave" in str(e.value).lower() and e.value.reintentable


@pytest.mark.parametrize("respuesta,reintentable", [
    ((429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "quota"}}), True),
    ((503, {"error": {"message": "overloaded"}}), True),
    (OSError("sin red"), True),
    ((400, {"error": {"status": "INVALID_ARGUMENT", "message": "Unsupported MIME type"}}), False),
])
def test_errores_reintentables_o_no(respuesta, reintentable):
    with pytest.raises(gemini.ErrorIA) as e:
        gemini.transcribir("CLAVE", "gemini-3.5-flash", b"audio", "audio/ogg", http=Http(respuesta))
    assert e.value.reintentable is reintentable


def test_transcribir_manda_el_audio_y_devuelve_el_texto():
    http = Http(texto("Hola, me llamo Ana Pérez y trabajé en Farmacia Carol."))
    t = gemini.transcribir("CLAVE", "gemini-3.5-flash", b"OGGDATA", "audio/ogg", http=http)
    assert t == "Hola, me llamo Ana Pérez y trabajé en Farmacia Carol."
    metodo, url, headers, cuerpo = http.pedidos[0]
    assert url.endswith("/models/gemini-3.5-flash:generateContent")
    partes = cuerpo["contents"][0]["parts"]
    assert partes[1]["inline_data"] == {"mime_type": "audio/ogg", "data": base64.b64encode(b"OGGDATA").decode()}
    assert "español" in partes[0]["text"]


def test_audio_demasiado_grande_no_se_manda():
    with pytest.raises(gemini.ErrorIA) as e:
        gemini.transcribir("CLAVE", "m", b"x" * (gemini.MAX_AUDIO + 1), "audio/ogg", http=Http())
    assert not e.value.reintentable


def test_respuesta_vacia_o_bloqueada():
    with pytest.raises(gemini.ErrorIA):
        gemini.transcribir("CLAVE", "m", b"a", "audio/ogg", http=Http((200, {"promptFeedback": {"blockReason": "SAFETY"}})))


def test_extraer_pide_json_con_esquema_y_lo_devuelve():
    propuesta = {"nombre": "Ana Pérez", "telefono": "809-555-0101", "experiencia": [{"puesto": "Cajera", "empresa": "Farmacia Carol", "fechas": "2019 – 2023", "logros": ["Atención al cliente"]}],
                 "habilidades": ["Excel"]}
    http = Http(texto(json.dumps(propuesta)))
    r = gemini.extraer_curriculum("CLAVE", "gemini-3.5-flash", "Me llamo Ana...", {"nombre": ""}, http=http)
    assert r == propuesta
    cuerpo = http.pedidos[0][3]
    assert cuerpo["generationConfig"]["responseMimeType"] == "application/json"
    assert "experiencia" in cuerpo["generationConfig"]["responseSchema"]["properties"]
    assert "No inventes" in cuerpo["contents"][0]["parts"][0]["text"]


def test_extraer_con_json_roto():
    with pytest.raises(gemini.ErrorIA):
        gemini.extraer_curriculum("CLAVE", "m", "texto", {}, http=Http(texto("esto no es json")))


@pytest.mark.parametrize("nombre,mime", [("nota.opus", "audio/ogg"), ("a.OGG", "audio/ogg"), ("a.mp3", "audio/mp3"),
                                          ("a.m4a", "audio/aac"), ("a.wav", "audio/wav"), ("a.aac", "audio/aac")])
def test_tipo_de_audio(nombre, mime):
    assert gemini.tipo_de_audio(nombre) == mime
