"""Escáner falso para pruebas y para la demo fuera de Windows: una hoja Carta con unas líneas."""
from PIL import Image, ImageDraw

from . import Dispositivo


class Falso:
    def listar(self) -> list[Dispositivo]:
        return [Dispositivo("falso", "EPSON L355 Series (escáner de prueba)")]

    def escanear(self, id: str, color: bool, dpi: int) -> Image.Image:
        img = Image.new("RGB", (round(8.5 * dpi), round(11 * dpi)), "white")
        d = ImageDraw.Draw(img)
        for i in range(12):
            y = dpi + i * dpi // 2
            d.rectangle((dpi, y, img.width - dpi, y + dpi // 10), fill=(40, 40, 40))
        d.ellipse((img.width - 3 * dpi, dpi // 2, img.width - dpi, 2 * dpi), fill=(30, 120, 220))
        return img if color else img.convert("L")
