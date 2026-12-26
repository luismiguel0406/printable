"""Estimación de precio e impresión de trabajos."""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from PIL import Image

from perfiles.models import PerfilImpresion
from tarifas.precio import PrecioPagina, cargar_tarifas, precio_pagina

from .cobertura import Cobertura, medir_cobertura, porcentaje_con_tinta
from .conversion import Documento
from .raster import Escala, rasterizar

ALTO_MINIATURA = 300


@dataclass
class DetallePagina:
    numero: int
    cobertura: Cobertura
    precio: PrecioPagina
    miniatura: Image.Image
    tramo: str = ""
    porcentaje: float = 0.0
    con_color: bool = False


@dataclass
class Estimacion:
    detalles: list[DetallePagina]
    copias: int
    total: Decimal


def _miniatura(img: Image.Image, color: bool = True) -> Image.Image:
    """Vista previa de la hoja; en gris si el perfil imprime en escala de grises, como saldrá."""
    ancho = max(1, round(img.width * ALTO_MINIATURA / img.height))
    mini = img.resize((ancho, ALTO_MINIATURA), Image.Resampling.LANCZOS)
    return mini if color else mini.convert("L").convert("RGB")


def estimar(
    doc: Documento, perfil: PerfilImpresion, paginas: list[int], copias: int, escala: Escala
) -> Estimacion:
    from perfiles.tramos import tramo_para

    from .color import es_color

    tarifas = cargar_tarifas(perfil.impresora)
    area = perfil.area_cm2()
    detalles = []
    imagenes = rasterizar(doc, perfil.info_papel(), escala, settings.DPI_MEDICION, paginas)
    for numero, img in zip(paginas, imagenes):
        cob = medir_cobertura(img, monocromo=not perfil.color)
        con_color = perfil.color and es_color(img)
        pct = porcentaje_con_tinta(img)
        tramo = tramo_para(perfil, pct, con_color)
        try:  # costo real de tinta y papel: solo referencia para el dueño
            costo = precio_pagina(
                cob, area, perfil.tipo_papel.nombre, perfil.tamano, perfil.factor_calidad, tarifas
            )
            precio = PrecioPagina(costo.papel, costo.tinta, costo.costo, tramo.precio)
        except KeyError:
            precio = PrecioPagina(None, None, None, tramo.precio)
        detalles.append(DetallePagina(numero, cob, precio, _miniatura(img, perfil.color), tramo.nombre, pct, con_color))
    total = sum((d.precio.precio for d in detalles), Decimal(0)) * copias
    return Estimacion(detalles, copias, total)


def crear_trabajo_desde(ruta: Path, nombre: str, origen: str):
    """Crea un Trabajo con un archivo que ya está dentro de MEDIA_ROOT.

    Normaliza, cuenta páginas y clasifica B/N o color. Lanza ArchivoNoValido.
    """
    from pathlib import Path

    from .color import paginas_con_color
    from .conversion import normalizar
    from .models import Trabajo

    ruta = Path(ruta)
    doc = normalizar(ruta, ruta.parent / f"{ruta.stem}_pdf")
    try:
        colores = paginas_con_color(doc)
    except Exception:  # la clasificación es una ayuda: no debe impedir imprimir
        colores = []
    from curriculos.detector import revisar

    tipo_cv = revisar(doc.ruta) if doc.tipo == "pdf" else ""
    autor_cv, del_negocio = "", False
    if tipo_cv:
        from curriculos.autor import autores
        from curriculos.models import ConfigCurriculos

        nombres = autores(ruta)
        propios = set(ConfigCurriculos.cargar().lista_autores())
        coincide = [n for n in nombres if " ".join(n.lower().split()) in propios]
        del_negocio = bool(coincide)
        autor_cv = (coincide or nombres or [""])[0][:120]
    estado_cv, tipo_servicio, reconocido, cv = "", "", False, None
    if tipo_cv:
        from curriculos.identificar import identificar

        r = identificar(doc.ruta, ruta)
        estado_cv = "pendiente" if r.tipo else "printable"
        tipo_servicio, reconocido, cv = r.tipo, r.reconocido, r.curriculum
    carta_estado = ""
    if not tipo_cv and doc.tipo == "pdf":
        from cartas import detector as detector_cartas
        from cartas import identificar as id_cartas

        if id_cartas.tiene_referencia(doc.ruta, ruta) or detector_cartas.es_carta(doc.ruta):
            carta_estado = "pagada" if id_cartas.pagada(doc.ruta, ruta) else "pendiente"
    trabajo = Trabajo(
        nombre_original=nombre[:255], origen=origen, ruta_normalizada=str(doc.ruta), carta_estado=carta_estado,
        tipo_documento=doc.tipo, total_paginas=doc.paginas, paginas_color=colores,
        curriculum_estado=estado_cv, curriculum_tipo=tipo_servicio, curriculum_reconocido=reconocido, curriculum_codigo=cv.pk if cv else "",
        curriculum_autor=autor_cv, curriculum_del_negocio=del_negocio,
    )
    trabajo.archivo.name = str(ruta.relative_to(Path(settings.MEDIA_ROOT))).replace("\\", "/")
    trabajo.save()
    return trabajo


ALTO_MINIATURA_SELECTOR = 160


def miniaturas_paginas(trabajo) -> list[str]:
    """URLs de una miniatura por página (se generan una vez y quedan en media/miniaturas/<id>/)."""
    from pathlib import Path

    import pymupdf

    carpeta = Path(settings.MEDIA_ROOT) / "miniaturas" / str(trabajo.pk)
    carpeta.mkdir(parents=True, exist_ok=True)
    urls = []
    doc = documento_de(trabajo)
    pdf = pymupdf.open(doc.ruta) if doc.tipo == "pdf" else None
    try:
        for n in range(1, trabajo.total_paginas + 1):
            archivo = carpeta / f"{n}.png"
            if not archivo.exists():
                if pdf is not None:
                    pagina = pdf[n - 1]
                    zoom = ALTO_MINIATURA_SELECTOR / pagina.rect.height
                    pagina.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).save(archivo)
                else:
                    from PIL import ImageOps

                    with Image.open(doc.ruta) as img:
                        img = ImageOps.exif_transpose(img).convert("RGB")
                        img.thumbnail((ALTO_MINIATURA_SELECTOR * 2, ALTO_MINIATURA_SELECTOR))
                        img.save(archivo)
            urls.append(f"{settings.MEDIA_URL}miniaturas/{trabajo.pk}/{n}.png")
    finally:
        if pdf is not None:
            pdf.close()
    return urls


def tarifas_en_cero(perfil: PerfilImpresion) -> bool:
    """Todos los tramos del perfil en 0: el precio saldría RD$ 0."""
    return not perfil.tramos.exclude(precio=0).exists()


def documento_de(trabajo) -> Documento:
    from pathlib import Path

    return Documento(Path(trabajo.ruta_normalizada), trabajo.tipo_documento, trabajo.total_paginas)


def guardar_estimacion(trabajo, est: Estimacion, perfil: PerfilImpresion, paginas, escala) -> None:
    trabajo.perfil = perfil
    trabajo.perfil_nombre = perfil.nombre
    trabajo.impresora = perfil.impresora
    trabajo.escala = escala
    trabajo.paginas = paginas
    trabajo.copias = est.copias
    trabajo.coberturas = [d.cobertura.como_dict() for d in est.detalles]
    trabajo.precio_unitario_por_pagina = [str(d.precio.precio) for d in est.detalles]
    trabajo.area_cm2 = perfil.area_cm2()
    trabajo.factor_calidad = perfil.factor_calidad
    trabajo.total = est.total
    trabajo.estado = "estimado"
    trabajo.mensaje_error = ""
    trabajo.save()


def imprimir_trabajo(trabajo):
    from impresora import obtener_controlador
    from impresora.base import ErrorImpresora

    perfil = trabajo.perfil
    if perfil is None:
        raise ValueError("El perfil de este trabajo ya no existe. Elige otro y vuelve a calcular.")
    doc = documento_de(trabajo)
    # El vigilante solo deja pasar trabajos enviados hace poco (ver vigilancia.es_del_sistema).
    from django.utils import timezone

    trabajo.enviado_en = timezone.now()
    trabajo.id_cola, trabajo.impresora_cola = None, perfil.impresora.nombre_windows
    trabajo.save(update_fields=["enviado_en", "id_cola", "impresora_cola"])

    def al_iniciar(id_cola):
        from .models import Trabajo

        trabajo.id_cola = id_cola
        Trabajo.objects.filter(pk=trabajo.pk).update(id_cola=id_cola)

    def paginas():
        for _ in range(trabajo.copias):
            yield from rasterizar(
                doc, perfil.info_papel(), trabajo.escala, settings.DPI_IMPRESION, trabajo.paginas
            )

    try:
        obtener_controlador().imprimir(
            perfil.impresora.nombre_windows, bytes(perfil.devmode), paginas(),
            f"Printable#{trabajo.pk} {trabajo.nombre_original}", al_iniciar=al_iniciar,
        )
    except ErrorImpresora as e:
        # El intento fallido queda como registro propio en el historial; el trabajo
        # original sigue disponible para reintentar.
        from .models import Trabajo

        fallido = Trabajo.objects.get(pk=trabajo.pk)
        fallido.pk = None
        fallido.estado = "error"
        fallido.mensaje_error = str(e)
        fallido.save()
        return fallido
    trabajo.estado = "impreso"
    trabajo.mensaje_error = ""
    trabajo.save()
    return trabajo
