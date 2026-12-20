"""Cliente mínimo de la API de Gemini (Google). `http` se inyecta en las pruebas.

Solo lo usa el vigilante (SYSTEM), que es quien puede leer la clave guardada en la carpeta protegida.
"""

import base64
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

API = "https://generativelanguage.googleapis.com/v1beta"
MAX_AUDIO = 19 * 1024 * 1024  # el pedido completo no puede pasar de 20 MB
TIPOS_AUDIO = {".opus": "audio/ogg", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".mp3": "audio/mp3", ".wav": "audio/wav",
               ".m4a": "audio/aac", ".aac": "audio/aac", ".flac": "audio/flac", ".aiff": "audio/aiff"}


class ErrorIA(Exception):
    def __init__(self, mensaje: str, reintentable: bool):
        super().__init__(mensaje)
        self.reintentable = reintentable


def http_real(metodo, url, headers, datos=None):
    req = urllib.request.Request(url, data=datos.encode() if isinstance(datos, str) else datos, headers=headers, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            cuerpo = json.loads(e.read() or b"{}")
        except ValueError:
            cuerpo = {}
        return e.code, cuerpo


def tipo_de_audio(nombre: str) -> str:
    return TIPOS_AUDIO.get(Path(nombre).suffix.lower(), "audio/ogg")


def _llamar(http, metodo, ruta, clave, cuerpo=None) -> dict:
    headers = {"x-goog-api-key": clave, "Content-Type": "application/json"}
    try:
        status, respuesta = (http or http_real)(metodo, f"{API}{ruta}", headers, json.dumps(cuerpo) if cuerpo else None)
    except (OSError, ValueError) as e:
        raise ErrorIA("No hay conexión con Gemini. Se vuelve a intentar sola cuando vuelva el internet.", True) from e
    if status == 200:
        return respuesta
    error = (respuesta or {}).get("error", {})
    texto = f"{error.get('status', '')} {error.get('message', '')}".lower()
    if "api key" in texto or "api_key" in texto or status in (401, 403):
        raise ErrorIA("Gemini no aceptó la clave. Revísala en Documentos → IA (Gemini).", True)
    if status == 429 or "resource_exhausted" in texto or "quota" in texto:
        raise ErrorIA("Se acabó el saldo o el límite de uso de la clave de Gemini. Se vuelve a intentar más tarde.", True)
    if status >= 500:
        raise ErrorIA("Gemini no está respondiendo en este momento. Se vuelve a intentar sola.", True)
    raise ErrorIA(f"Gemini no pudo procesarlo ({error.get('message', status)}).", False)


def elegir_modelo(clave: str, http=None) -> str:
    """El Flash estable más nuevo que haya (así no hay que tocar nada cuando Google cambie de versión)."""
    modelos = _llamar(http, "GET", "/models?pageSize=200", clave).get("models", [])
    nombres = [m["name"].removeprefix("models/") for m in modelos if "generateContent" in m.get("supportedGenerationMethods", [])]

    def version(n):
        return tuple(int(x) for x in re.match(r"gemini-(\d+(?:\.\d+)*)", n).group(1).split("."))
    for patron in (r"gemini-\d+(?:\.\d+)*-flash", r"gemini-\d+(?:\.\d+)*-flash-lite"):
        elegibles = [n for n in nombres if re.fullmatch(patron, n)]
        if elegibles:
            return max(elegibles, key=version)
    if candidatos := [n for n in nombres if n.startswith("gemini-")]:
        return candidatos[0]
    raise ErrorIA("La clave funciona, pero no tiene ningún modelo Gemini disponible.", False)


def _texto(respuesta: dict) -> str:
    partes = ((respuesta.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    texto = "".join(p.get("text", "") for p in partes).strip()
    if not texto:
        raise ErrorIA("Gemini no devolvió texto para esto.", False)
    return texto


PROMPT_AUDIO = ("Transcribe en español este audio de un cliente de una papelería de República Dominicana que dicta los "
                "datos de su currículum. Escribe exactamente lo que dice, con puntuación, sin resumir ni agregar nada. "
                "Escribe los números de teléfono y años con dígitos. Si no se oye nada, responde: (no se escuchó nada)")


def transcribir(clave: str, modelo: str, audio: bytes, mime: str, http=None) -> str:
    if len(audio) > MAX_AUDIO:
        raise ErrorIA("El audio es demasiado grande (más de 19 MB). Mándalo en partes más cortas.", False)
    cuerpo = {"contents": [{"parts": [{"text": PROMPT_AUDIO},
                                      {"inline_data": {"mime_type": mime, "data": base64.b64encode(audio).decode()}}]}],
              "generationConfig": {"temperature": 0}}
    return _texto(_llamar(http, "POST", f"/models/{modelo}:generateContent", clave, cuerpo))


def _texto_de(campos):
    return {"type": "OBJECT", "properties": {c: {"type": "STRING"} for c in campos}}


ESQUEMA_CV = {"type": "OBJECT", "properties": {
    **{c: {"type": "STRING"} for c in ("nombre", "puesto", "telefono", "correo", "direccion", "nacimiento", "perfil")},
    "experiencia": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "puesto": {"type": "STRING"}, "empresa": {"type": "STRING"}, "fechas": {"type": "STRING"},
        "logros": {"type": "ARRAY", "items": {"type": "STRING"}}}}},
    "estudios": {"type": "ARRAY", "items": _texto_de(("titulo", "institucion", "fechas"))},
    "idiomas": {"type": "ARRAY", "items": _texto_de(("idioma", "nivel"))},
    "referencias": {"type": "ARRAY", "items": _texto_de(("nombre", "empresa", "telefono"))},
    "habilidades": {"type": "ARRAY", "items": {"type": "STRING"}},
}}

PROMPT_CV = """Eres asistente de una papelería de República Dominicana que hace currículums.
Con los textos de abajo (dictados por el cliente, escritos por él, o sacados de su currículum viejo), llena los datos del currículum.
Reglas:
- No inventes nada: usa solo lo que dicen los textos. Si algo no aparece, déjalo vacío.
- Escribe en español correcto, con mayúsculas y tildes, en tono profesional y breve.
- «perfil»: 2 o 3 líneas sobre la persona, solo con lo que se sabe de ella.
- «fechas»: con años, así: «2019 – 2023», o «2021 – actual» si todavía trabaja o estudia ahí.
- «logros»: frases cortas, una por tarea o logro.
- «telefono» y «correo»: los del cliente (no los de sus referencias).
- Los teléfonos de las referencias van en «referencias».
Lo que ya está escrito en el formulario (no lo repitas en listas): {actual}

Textos:
{textos}"""


def extraer_curriculum(clave: str, modelo: str, textos: str, actual: dict, http=None) -> dict:
    cuerpo = {"contents": [{"parts": [{"text": PROMPT_CV.format(actual=json.dumps(actual, ensure_ascii=False)[:4000],
                                                                 textos=textos[:30000])}]}],
              "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json", "responseSchema": ESQUEMA_CV}}
    texto = _texto(_llamar(http, "POST", f"/models/{modelo}:generateContent", clave, cuerpo))
    try:
        datos = json.loads(texto)
    except ValueError as e:
        raise ErrorIA("Gemini devolvió algo que no se pudo leer. Prueba otra vez.", False) from e
    if not isinstance(datos, dict):
        raise ErrorIA("Gemini devolvió algo que no se pudo leer. Prueba otra vez.", False)
    return datos
