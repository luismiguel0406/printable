"""Importa la carpeta de documentos de antes de Printable (Word y PDF de currículums y cartas).

Cada currículum o carta se copia a la carpeta de documentos con la marca de Printable, se registra (huella del texto,
nombre, teléfono, correo) y queda como «Importado». La carpeta vieja no se toca.
"""

import logging
import re
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from . import carpeta, ocr

log = logging.getLogger(__name__)
EXTENSIONES = {".pdf", ".docx", ".doc"}
MAX_BYTES = 25 * 1024 * 1024
ARCHIVO_ESTADO = ".importacion.json"
_hilo: threading.Thread | None = None
_candado = threading.Lock()

TIPOS_CARTA = [(r"\bcarta de recomendacion\b", "recomendacion"), (r"\bcarta de no objecion\b", "no_objecion"),
               (r"\bcarta de renuncia\b|\brenunciar\b", "renuncia"), (r"\bsolicitud de vacaciones\b|\bvacaciones\b", "vacaciones"),
               (r"\botorgo (un )?poder\b|^\s*poder\b", "poder"), (r"\bcarta de trabajo\b|\bhacemos constar\b", "trabajo")]
NO_NOMBRE = re.compile(r"curr[ií]cul|hoja de vida|resume|perfil|datos|personal|objetivo|experiencia|educaci|carta|"
                       r"referencia|habilidad|tel[eé]fono|correo|direcci|c[eé]dula|profesi|acerca|contacto|sobre m|"
                       r"aptitud|idioma|formaci|estudio|logro|competencia|vitae|plantilla|[0-9@\[\]]", re.I)


# --- estado (para la pantalla, que pregunta cada pocos segundos) ---------------------------------------------------
def leer_estado() -> dict:
    return carpeta.leer_json(carpeta.raiz() / ARCHIVO_ESTADO, {}) or {}


def _guardar_estado(estado: dict) -> None:
    carpeta.escribir_json_atomico(carpeta.raiz() / ARCHIVO_ESTADO, estado)


def en_curso() -> bool:
    return bool(_hilo and _hilo.is_alive())


def empezar(origen: Path) -> None:
    global _hilo
    with _candado:
        if en_curso():
            return
        if not getattr(settings, "IMPORTAR_EN_SEGUNDO_PLANO", True):
            importar(origen)
            return
        _hilo = threading.Thread(target=_correr, args=(origen,), daemon=True, name="importar-documentos")
        _hilo.start()


def _correr(origen: Path) -> None:
    from django.db import close_old_connections

    try:
        importar(origen)
    except Exception:
        log.exception("Falló la importación de %s", origen)
        _guardar_estado({**leer_estado(), "estado": "error", "mensaje": "La importación se detuvo por un error inesperado."})
    finally:
        close_old_connections()


# --- lectura de cada archivo ----------------------------------------------------------------------------------------
def _nombre_de_archivo(archivo: Path) -> str:
    texto = re.sub(r"[_\-.]+", " ", archivo.stem)
    texto = re.sub(r"\b(cv|c v|curriculum|currículum|curriculo|hoja de vida|carta( de)?( trabajo)?|actualizado|final|nuevo|copia|plantilla|[0-9a-f]{8}|\d+)\b",
                   " ", texto, flags=re.I)
    return " ".join(texto.split())


def _propio(texto: str) -> str:
    from curriculos.datos import nombre_propio

    texto = " ".join(texto.split())
    return nombre_propio(texto.lower()) if texto.isupper() or texto.islower() else texto


def _estilo(linea: str) -> str:
    return "mayus" if linea.isupper() else "titulo" if linea.istitle() or linea[:1].isupper() else "otro"


def _parece_nombre(linea: str) -> bool:
    palabras = linea.split()
    return (1 <= len(palabras) <= 4 and not NO_NOMBRE.search(linea) and not any(len(p) == 1 for p in palabras)
            and bool(re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' .-]+", linea)))


def nombre_de_cv(texto: str, archivo: Path) -> str:
    """El nombre suele estar arriba, a veces partido en varias líneas («Marelyn / Nairoby / Báez Serrano»)."""
    lineas = [l.strip() for l in texto.splitlines() if l.strip()][:8]
    for i, linea in enumerate(lineas):
        if not _parece_nombre(linea):
            continue
        partes = [linea]
        for siguiente in lineas[i + 1:]:
            juntas = len(" ".join(partes + [siguiente]).split())
            if not _parece_nombre(siguiente) or _estilo(siguiente) != _estilo(linea) or juntas > 5 \
                    or len(" ".join(partes).split()) >= 2 and len(siguiente.split()) == 1 and len(partes) == 1:
                break
            partes.append(siguiente)
        if len(" ".join(partes).split()) >= 2:
            return _propio(" ".join(partes))
    return _propio(_nombre_de_archivo(archivo)) or "Sin nombre"


def persona_de_carta(texto: str, archivo: Path) -> str:
    m = re.search(r"(?:el señor|la señora|al señor|a la señora|señor|señora|Yo,)\s+((?:[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÜÑáéíóúüñ'-]+\s*){2,5})",
                  " ".join(texto.split()))
    if m:
        return _propio(re.split(r"\s*,", m.group(1))[0].strip())
    return _propio(_nombre_de_archivo(archivo)) or "Sin nombre"


def empresa_de_carta(texto: str) -> str:
    """El membrete: la primera línea, si está en mayúsculas y no es el título de la carta."""
    for linea in [l.strip() for l in texto.splitlines() if l.strip()][:3]:
        if linea.isupper() and not re.search(r"\bCARTA\b|\bPODER\b|SOLICITUD|A QUIEN", linea) and len(linea) <= 80:
            return _propio(linea)
    return ""


def tipo_de_carta(plano: str) -> str:
    return next((tipo for patron, tipo in TIPOS_CARTA if re.search(patron, plano)), "trabajo")


def _pdf_de(archivo: Path, temporal: Path) -> Path:
    if archivo.suffix.lower() == ".pdf":
        return archivo
    from trabajos.conversion import convertir_word_a_pdf

    return convertir_word_a_pdf(archivo, temporal)


def _marcar_docx(ruta: Path, ficha: str) -> None:
    """Pone la marca en las propiedades del Word sin tocar el resto del archivo."""
    with zipfile.ZipFile(ruta) as z:
        contenido = {n: z.read(n) for n in z.namelist()}
        infos = {i.filename: i for i in z.infolist()}
    core = contenido.get("docProps/core.xml")
    if core is None:
        return
    xml = core.decode("utf-8")
    if "<cp:keywords" in xml:
        xml = re.sub(r"<cp:keywords\s*/>|<cp:keywords>.*?</cp:keywords>", f"<cp:keywords>{ficha}</cp:keywords>", xml, flags=re.S)
    else:
        xml = xml.replace("</cp:coreProperties>", f"<cp:keywords>{ficha}</cp:keywords></cp:coreProperties>")
    contenido["docProps/core.xml"] = xml.encode("utf-8")
    tmp = ruta.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, datos in contenido.items():
            z.writestr(infos[nombre], datos)
    tmp.replace(ruta)


def _copiar_marcado(archivo: Path, destino_dir: Path, codigo: str, espacio: str) -> None:
    from curriculos import sello

    copia = destino_dir / archivo.name
    shutil.copy2(archivo, copia)
    try:
        if copia.suffix.lower() == ".pdf":
            sello.sellar(copia, codigo, espacio)
        elif copia.suffix.lower() == ".docx":
            _marcar_docx(copia, sello.ficha(codigo, espacio))
        # .doc (Word viejo): no se puede marcar por dentro; queda reconocido por su huella y sus datos
    except Exception:
        log.warning("No se pudo marcar %s; queda reconocido por su huella", copia, exc_info=True)


def _importar_cv(archivo: Path, pdf: Path, texto: str) -> None:
    from curriculos import almacen
    from curriculos.datos import vacio
    from curriculos.identificar import registrar
    from curriculos.transcribir import detectar

    hallado = detectar(texto)
    nombre = nombre_de_cv(texto, archivo)
    telefono = hallado["telefonos"][0] if hallado["telefonos"] else ""
    datos = {**vacio(), "nombre": nombre, "telefono": telefono, "correo": hallado["correos"][0] if hallado["correos"] else ""}
    cv = almacen.Curriculum(cliente=nombre, telefono=telefono, datos=datos, importado=True, origen=str(archivo),
                            usuario="importado")
    cv.save()
    _copiar_marcado(archivo, cv.carpeta, cv.pk, "cv")
    almacen.agregar_texto(cv, texto.strip()[:20000], "Texto del documento importado")
    registrar(pdf, curriculum=cv)


def _importar_carta(archivo: Path, pdf: Path, texto: str, plano: str) -> None:
    from cartas import almacen
    from cartas.identificar import registrar

    persona = persona_de_carta(texto, archivo)
    empresa = empresa_de_carta(texto)
    carta = almacen.Carta(tipo=tipo_de_carta(plano), persona=persona, empresa=empresa,
                          datos={"nombre": persona, "empresa": empresa}, importado=True,
                          origen=str(archivo), usuario="importado")
    carta.save()
    _copiar_marcado(archivo, carta.carpeta, carta.pk, "carta")
    (carta.carpeta / "texto.txt").write_text(texto.strip(), encoding="utf-8")
    registrar(pdf, carta=carta)


def _ya_importados() -> set[str]:
    from cartas import almacen as almacen_cartas
    from curriculos import almacen

    return {d.origen for d in almacen.todos() if d.importado} | {c.origen for c in almacen_cartas.todas() if c.importado}


def importar(origen: Path, avance=None) -> dict:
    from cartas import detector as detector_cartas
    from curriculos import detector

    origen = Path(origen)
    archivos = sorted(p for p in origen.rglob("*") if p.is_file() and p.suffix.lower() in EXTENSIONES
                      and not p.name.startswith("~$") and carpeta.raiz() not in p.parents)
    resumen = {"estado": "importando", "origen": str(origen), "total": len(archivos), "hechos": 0, "curriculos": 0,
               "cartas": 0, "repetidos": 0, "saltados": [], "errores": [], "empezo": timezone.now().isoformat()}
    _guardar_estado(resumen)
    hechos_antes = _ya_importados()
    with tempfile.TemporaryDirectory() as temporal:
        for i, archivo in enumerate(archivos):
            relativo = str(archivo.relative_to(origen))
            try:
                if str(archivo) in hechos_antes:
                    resumen["repetidos"] += 1
                elif archivo.stat().st_size > MAX_BYTES:
                    resumen["saltados"].append(relativo)
                else:
                    pdf = _pdf_de(archivo, Path(temporal) / str(i))
                    texto = detector.texto(pdf)
                    tipo, texto_cv = detector.analizar(pdf)
                    if tipo in ("cv", "printable"):
                        _importar_cv(archivo, pdf, texto_cv)
                        resumen["curriculos"] += 1
                    elif detector_cartas.es_carta(pdf):
                        _importar_carta(archivo, pdf, texto, detector.plano(texto))
                        resumen["cartas"] += 1
                    else:
                        # hoja por hoja: anexos delante de la hoja de vida y hojas que son una imagen
                        paginas = ocr.texto_por_pagina(pdf)
                        leido = "\n".join(paginas)
                        if (inicio := detector.buscar_cv(paginas)) is not None:
                            _importar_cv(archivo, pdf, "\n".join(paginas[inicio:]))
                            resumen["curriculos"] += 1
                        elif len(paginas) <= detector_cartas.MAX_PAGINAS and detector_cartas.es_texto_carta(leido):
                            _importar_carta(archivo, pdf, leido, detector.plano(leido))
                            resumen["cartas"] += 1
                        else:
                            resumen["saltados"].append(relativo)
            except Exception as e:  # un archivo dañado no detiene el resto
                log.info("No se pudo importar %s: %s", archivo, e)
                resumen["errores"].append(relativo)
            resumen["hechos"] = i + 1
            if i % 5 == 0 or i + 1 == len(archivos):
                _guardar_estado(resumen)
                if avance:
                    avance(resumen)
    resumen.update(estado="listo", termino=timezone.now().isoformat())
    _guardar_estado(resumen)
    return resumen
