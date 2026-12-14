"""Varias imágenes en hojas carta: cuadrícula N por hoja y fotos a hoja completa.

Es lo mismo que hace la skill «word-images-grid», pero el resultado es un PDF que va directo a Imprimir.
- Cuadrícula: 2 = 1×2 vertical, 4 = 2×2 horizontal, 6 = 2×3 vertical, 9 = 3×3 vertical.
  «llenar» recorta al centro para que no queden huecos; «completa» encaja la foto sin recortarla.
- Hoja completa (y «1 por hoja»): cada foto en su hoja, sin recortar, horizontal o vertical según la foto.
  Las marcadas «hoja completa aparte» van al final, como los anexos de la skill.
"""

import math
from pathlib import Path

from PIL import Image, ImageOps

CARTA = (8.5, 11.0)  # pulgadas
MARGEN = 0.5
SEPARACION = 0.12
DISTRIBUCION = {2: (1, 2, "vertical"), 4: (2, 2, "horizontal"), 6: (2, 3, "vertical"), 9: (3, 3, "vertical")}
ORIENTACIONES = ("auto", "vertical", "horizontal")
# (columnas, filas) según la orientación de la hoja
REJILLA = {2: {"vertical": (1, 2), "horizontal": (2, 1)}, 4: {"vertical": (2, 2), "horizontal": (2, 2)},
           6: {"vertical": (2, 3), "horizontal": (3, 2)}, 9: {"vertical": (3, 3), "horizontal": (3, 3)}}
POR_HOJA = (1, 2, 4, 6, 9)
BLANCO = (255, 255, 255)


def cuantas_hojas(en_cuadricula: int, por_hoja: int, completas: int) -> int:
    if por_hoja == 1:
        return en_cuadricula + completas
    return math.ceil(en_cuadricula / por_hoja) + completas


def _hoja(horizontal: bool, dpi: int) -> Image.Image:
    w, h = (int(CARTA[1] * dpi), int(CARTA[0] * dpi)) if horizontal else (int(CARTA[0] * dpi), int(CARTA[1] * dpi))
    return Image.new("RGB", (w, h), BLANCO)


def celdas(por_hoja: int, tamano: tuple[int, int], dpi: int) -> list[tuple[int, int, int, int]]:
    w, h = tamano
    cols, filas = REJILLA[por_hoja]["horizontal" if w > h else "vertical"]
    m, s = MARGEN * dpi, SEPARACION * dpi
    cw, ch = (w - 2 * m - (cols - 1) * s) / cols, (h - 2 * m - (filas - 1) * s) / filas
    salida = []
    for f in range(filas):
        for c in range(cols):
            x0, y0 = m + c * (cw + s), m + f * (ch + s)
            salida.append((round(x0), round(y0), round(x0 + cw), round(y0 + ch)))
    return salida


def _abrir(ruta) -> Image.Image:
    with Image.open(ruta) as im:
        im = ImageOps.exif_transpose(im)  # fotos del celular: derechas
        if im.mode in ("RGBA", "LA", "P"):
            fondo = Image.new("RGB", im.size, BLANCO)
            im = im.convert("RGBA")
            fondo.paste(im, mask=im.split()[-1])
            return fondo
        return im.convert("RGB")


def _poner(hoja: Image.Image, img: Image.Image, caja, modo: str) -> None:
    x0, y0, x1, y1 = caja
    cw, ch = x1 - x0, y1 - y0
    w, h = img.size
    if modo == "llenar":
        r = cw / ch
        if w / h > r:
            nw = int(h * r)
            img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:
            nh = int(w / r)
            img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
        img = img.resize((cw, ch), Image.Resampling.LANCZOS)
        hoja.paste(img, (x0, y0))
    else:
        esc = min(cw / w, ch / h)
        nw, nh = max(1, int(w * esc)), max(1, int(h * esc))
        img = img.resize((nw, nh), Image.Resampling.LANCZOS)
        hoja.paste(img, (x0 + (cw - nw) // 2, y0 + (ch - nh) // 2))


def _hoja_completa(img: Image.Image, dpi: int, modo: str = "completa", orientacion: str = "auto") -> Image.Image:
    horizontal = img.width > img.height if orientacion == "auto" else orientacion == "horizontal"
    hoja = _hoja(horizontal, dpi)
    m = int(MARGEN * dpi)
    _poner(hoja, img, (m, m, hoja.width - m, hoja.height - m), modo)
    return hoja


def componer(fotos: list[tuple[Path, bool]], por_hoja: int, modo: str = "llenar", dpi: int = 200,
             orientacion: str = "auto") -> list[Image.Image]:
    """`fotos`: (ruta, hoja_completa_aparte) en el orden elegido. Devuelve las hojas como imágenes.
    `orientacion`: «auto» (como la skill: 4 por hoja horizontal, el resto vertical) o fija para las hojas en cuadrícula
    (y para «1 por hoja»). Las fotos «hoja completa aparte» siempre siguen la orientación de la foto."""
    orientacion = orientacion if orientacion in ORIENTACIONES else "auto"
    if por_hoja not in POR_HOJA:
        raise ValueError(f"Imágenes por hoja no válido: {por_hoja}")
    modo = "completa" if modo == "completa" else "llenar"
    cuadricula = [r for r, aparte in fotos if not aparte]
    aparte = [r for r, a in fotos if a]
    hojas = []
    if por_hoja == 1:
        hojas += [_hoja_completa(_abrir(r), dpi, modo, orientacion) for r in cuadricula]
    else:
        horizontal = (DISTRIBUCION[por_hoja][2] if orientacion == "auto" else orientacion) == "horizontal"
        for i in range(0, len(cuadricula), por_hoja):
            hoja = _hoja(horizontal, dpi)
            for ruta, caja in zip(cuadricula[i:i + por_hoja], celdas(por_hoja, hoja.size, dpi)):
                _poner(hoja, _abrir(ruta), caja, modo)
            hojas.append(hoja)
    hojas += [_hoja_completa(_abrir(r), dpi) for r in aparte]
    return hojas


def guardar_pdf(hojas: list[Image.Image], salida: Path, dpi: int = 200) -> Path:
    if not hojas:
        raise ValueError("No hay hojas que guardar")
    hojas[0].save(salida, "PDF", resolution=dpi, save_all=True, append_images=hojas[1:], quality=90)
    return salida
