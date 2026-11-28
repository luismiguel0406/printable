"""Productos con los que arranca Papelería (lista del negocio, 28/11/2026).

Se cargan una sola vez con una migración. Si un artículo ya existe (mismo nombre, sin importar
mayúsculas) no se toca: así no se pisan precios editados desde Papelería → Artículos.
"""

from decimal import Decimal

PRODUCTOS = [
    ('Copia a color al por mayor', '7.00'),
    ('Copia B/N', '10.00'),
    ('Copia b/n al por mayor', '3.00'),
    ('Copia color', '25.00'),
    ('Escaneo', '25.00'),
    ('Contro ps5', '25.00'),
    ('Control gamecube', '25.00'),
    ('Dedales', '50.00'),
    ('Cartulina blanca', '25.00'),
    ('Cartulina Luminicas', '40.00'),
    ('Cartulina negra', '30.00'),
    ('Cartulina Roja', '30.00'),
    ('Cartulina Suaves', '20.00'),
    ('Foami brillo', '20.00'),
    ('Foami Liso', '10.00'),
    ('Folder', '10.00'),
    ('Folder Plastico', '30.00'),
    ('Hoja Maquinilla', '1.00'),
    ('Hojas de colores', '5.00'),
    ('Papel crespe', '25.00'),
    ('Papelografo', '20.00'),
    ('papelogrago Marron yarda', '15.00'),
    ('Sobre manila 9 * 12', '25.00'),
    ('Tabla Matematica', '40.00'),
    ('Impresion B/N PDF', '10.00'),
    ('Impresion Color PDF', '15.00'),
    ('Free fire venta', '1.00'),
    ('Photoshop y Edicion Documentos', '300.00'),
    ('Barra silicon grande', '25.00'),
    ('Barra silicon pequeña', '15.00'),
    ('Cable Alimentacion Pc', '150.00'),
    ('Cable HDMI', '250.00'),
    ('Cable Impresora', '200.00'),
    ('Cable iphone blanco', '225.00'),
    ('Cable samsung', '250.00'),
    ('Cable VGA', '200.00'),
    ('Cables Tipo C', '225.00'),
    ('Cargador Iphone', '200.00'),
    ('Cargador Samsung', '250.00'),
    ('Case PC', '900.00'),
    ('CD en blanco', '15.00'),
    ('Crayones', '40.00'),
    ('Ega 40Gr', '35.00'),
    ('Ega 60Gr', '50.00'),
    ('Ipad air 2 Forro', '600.00'),
    ('Lapicero', '15.00'),
    ('Lapiz', '10.00'),
    ('Marcadores', '20.00'),
    ('Mouse USB', '225.00'),
    ('Potecito escarcha', '20.00'),
    ('Silicon 30 ml', '45.00'),
    ('Silicon 250 ml', '120.00'),
    ('Silicon 500ml', '195.00'),
    ('Silicon 60 ml', '60.00'),
    ('Tarjeta Wifi USB', '600.00'),
    ('Teclado USB', '300.00'),
    ('UHU 60Ml', '140.00'),
]


def cargar(Articulo) -> int:
    existentes = {n.lower() for n in Articulo.objects.values_list("nombre", flat=True)}
    nuevos = [Articulo(nombre=n, precio=Decimal(p)) for n, p in PRODUCTOS if n.lower() not in existentes]
    Articulo.objects.bulk_create(nuevos)
    return len(nuevos)
