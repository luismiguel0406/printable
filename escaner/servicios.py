import io
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image

from papeleria.models import Articulo, LineaVenta, Venta

from .models import Escaneo, PaginaEscaneada

ARTICULO = "Escaneo"


class ArticuloFaltante(Exception):
    pass


def agregar_pagina(escaneo: Escaneo, img: Image.Image) -> PaginaEscaneada:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88, dpi=(escaneo.dpi, escaneo.dpi))
    numero = escaneo.hojas.count() + 1
    pagina = PaginaEscaneada(escaneo=escaneo, numero=numero)
    pagina.imagen.save(f"escaneo{escaneo.pk}_{numero}.jpg", ContentFile(buf.getvalue()), save=True)
    return pagina


def carpeta() -> Path:
    return Path(settings.CARPETA_ESCANEOS)


def ruta_archivo(escaneo: Escaneo) -> Path:
    return carpeta() / escaneo.archivo


def _guardar(escaneo: Escaneo, formato: str) -> str:
    hojas = list(escaneo.hojas.all())
    dia = datetime.now().strftime("%Y-%m-%d")
    nombre = f"escaneo_{datetime.now():%H%M%S}_{escaneo.pk}"
    destino = carpeta() / dia
    destino.mkdir(parents=True, exist_ok=True)
    if formato == "jpg" and len(hojas) == 1:
        ruta = destino / f"{nombre}.jpg"
        ruta.write_bytes(hojas[0].imagen.read())
    else:
        import pymupdf

        doc = pymupdf.open()
        for h in hojas:
            datos = h.imagen.read()
            with Image.open(io.BytesIO(datos)) as img:
                ancho, alto = img.size
            pt = 72 / escaneo.dpi
            pagina = doc.new_page(width=ancho * pt, height=alto * pt)
            pagina.insert_image(pagina.rect, stream=datos)
        ruta = destino / f"{nombre}.pdf"
        doc.save(ruta)
    return str(ruta.relative_to(carpeta()))


def cobrar(escaneo: Escaneo, formato: str) -> Venta:
    """Guarda el archivo para el cliente y cobra «Escaneo» × páginas como venta de Papelería."""
    paginas = escaneo.hojas.count()
    if not paginas:
        raise ValueError("No hay páginas escaneadas.")
    articulo = Articulo.objects.filter(nombre__iexact=ARTICULO, activo=True).first()
    if articulo is None:
        raise ArticuloFaltante("Agrega el artículo «Escaneo» con su precio en Papelería → Artículos.")
    with transaction.atomic():
        total = articulo.precio * paginas
        venta = Venta.objects.create(usuario=escaneo.usuario, total=total)
        LineaVenta.objects.create(venta=venta, articulo=articulo, nombre=articulo.nombre,
                                  precio_unitario=articulo.precio, cantidad=paginas, subtotal=total)
        escaneo.archivo = _guardar(escaneo, formato)
        escaneo.paginas = paginas
        escaneo.venta = venta
        escaneo.estado = "cobrado"
        escaneo.save(update_fields=["archivo", "paginas", "venta", "estado"])
    return venta


def total(escaneo: Escaneo) -> Decimal | None:
    articulo = Articulo.objects.filter(nombre__iexact=ARTICULO, activo=True).first()
    return articulo.precio * escaneo.hojas.count() if articulo else None
