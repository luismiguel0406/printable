"""Varias imágenes en hojas (como la skill word-images-grid): cuadrícula N por hoja y hojas completas."""
from pathlib import Path

import pytest
from PIL import Image

from trabajos import hojas_imagenes as hi

DPI = 50  # pequeño para que las pruebas sean rápidas


def casi(a, b, tol=8):
    """Las fotos de prueba son JPEG: un color puede variar uno o dos puntos."""
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def foto(tmp_path, nombre, w, h, color):
    p = tmp_path / nombre
    Image.new("RGB", (w, h), color).save(p)
    return p


@pytest.fixture
def fotos(tmp_path):
    return [foto(tmp_path, f"{i}.jpg", 1200, 800, c) for i, c in enumerate(
        [(255, 0, 0), (0, 160, 0), (0, 0, 255), (200, 200, 0), (0, 200, 200), (200, 0, 200)])]


def test_cuenta_de_hojas():
    assert hi.cuantas_hojas(6, 4, 0) == 2 and hi.cuantas_hojas(5, 4, 1) == 3 and hi.cuantas_hojas(9, 9, 0) == 1
    assert hi.cuantas_hojas(0, 4, 2) == 2


def test_cuatro_por_hoja_en_carta_horizontal(fotos):
    hojas = hi.componer([(p, False) for p in fotos], 4, "llenar", dpi=DPI)
    assert len(hojas) == 2
    assert hojas[0].size == (int(11 * DPI), int(8.5 * DPI))  # horizontal, como la skill


def test_seis_y_nueve_van_en_vertical(fotos):
    assert hi.componer([(p, False) for p in fotos], 6, "llenar", dpi=DPI)[0].size == (int(8.5 * DPI), int(11 * DPI))
    assert len(hi.componer([(p, False) for p in fotos], 9, "llenar", dpi=DPI)) == 1


def test_hoja_completa_aparte_al_final_y_con_su_orientacion(tmp_path, fotos):
    alta = foto(tmp_path, "alta.jpg", 600, 1400, (10, 10, 10))
    hojas = hi.componer([(fotos[0], False), (alta, True), (fotos[1], False)], 4, "llenar", dpi=DPI)
    assert len(hojas) == 2
    ultima = hojas[-1]
    assert ultima.size == (int(8.5 * DPI), int(11 * DPI))  # foto alta → hoja vertical
    assert casi(ultima.getpixel((ultima.width // 2, ultima.height // 2)), (10, 10, 10))


def test_llenar_no_deja_huecos_en_la_celda(fotos):
    h = hi.componer([(fotos[0], False)], 4, "llenar", dpi=DPI)[0]
    c = hi.celdas(4, h.size, DPI)[0]
    assert casi(h.getpixel((c[0] + 1, c[1] + 1)), (255, 0, 0)) and casi(h.getpixel((c[2] - 2, c[3] - 2)), (255, 0, 0))


def test_imagen_completa_no_recorta(tmp_path):
    ancha = foto(tmp_path, "ancha.jpg", 3000, 600, (0, 0, 255))
    h = hi.componer([(ancha, False)], 6, "completa", dpi=DPI)[0]
    x0, y0, x1, y1 = hi.celdas(6, h.size, DPI)[0]
    assert h.getpixel((x0 + 2, y0 + 2)) == (255, 255, 255)  # sobra espacio arriba: no se recortó
    assert casi(h.getpixel(((x0 + x1) // 2, (y0 + y1) // 2)), (0, 0, 255))


def test_uno_por_hoja_usa_la_orientacion_de_cada_foto(tmp_path, fotos):
    alta = foto(tmp_path, "alta.jpg", 600, 1400, (10, 10, 10))
    hojas = hi.componer([(fotos[0], False), (alta, False)], 1, "llenar", dpi=DPI)
    assert hojas[0].width > hojas[0].height and hojas[1].height > hojas[1].width


def test_respeta_la_rotacion_de_la_camara(tmp_path):
    """Las fotos del celular traen la orientación en EXIF: deben salir derechas."""
    p = tmp_path / "girada.jpg"
    im = Image.new("RGB", (1400, 600), (0, 0, 0))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotar 90°
    im.save(p, exif=exif)
    hojas = hi.componer([(p, True)], 4, "llenar", dpi=DPI)
    assert hojas[0].height > hojas[0].width


def test_guardar_pdf(tmp_path, fotos):
    salida = tmp_path / "hojas.pdf"
    hi.guardar_pdf(hi.componer([(p, False) for p in fotos], 4, "llenar", dpi=DPI), salida, DPI)
    assert salida.read_bytes().startswith(b"%PDF") and salida.read_bytes().count(b"/Type /Page\n") + salida.read_bytes().count(b"/Type /Page ") >= 1


def test_elegir_orientacion_de_las_hojas(fotos):
    vert = hi.componer([(p, False) for p in fotos], 4, "llenar", dpi=DPI, orientacion="vertical")
    hori = hi.componer([(p, False) for p in fotos], 6, "llenar", dpi=DPI, orientacion="horizontal")
    assert vert[0].height > vert[0].width and hori[0].width > hori[0].height
    assert len(hi.celdas(6, hori[0].size, DPI)) == 6
    c = hi.celdas(6, hori[0].size, DPI)
    assert len({x0 for x0, *_ in c}) == 3  # 3 columnas × 2 filas en horizontal


def test_dos_por_hoja_horizontal_van_lado_a_lado(fotos):
    h = hi.componer([(p, False) for p in fotos[:2]], 2, "llenar", dpi=DPI, orientacion="horizontal")[0]
    a, b = hi.celdas(2, h.size, DPI)
    assert a[1] == b[1] and a[0] < b[0]


def test_uno_por_hoja_con_orientacion_fija(tmp_path, fotos):
    hojas = hi.componer([(fotos[0], False)], 1, "llenar", dpi=DPI, orientacion="vertical")
    assert hojas[0].height > hojas[0].width
