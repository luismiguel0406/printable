"""WIA (Windows Image Acquisition): sirve con cualquier escáner que Windows reconozca."""
import tempfile
from pathlib import Path

from PIL import Image

from . import Dispositivo

TIPO_ESCANER = 1
FORMATO_PNG = "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}"
# Propiedades WIA del elemento a escanear
INTENCION, RESOLUCION_H, RESOLUCION_V = 6146, 6147, 6148
INTENCION_COLOR, INTENCION_GRISES = 1, 2


class Wia:
    def _com(self):
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()  # cada hilo de waitress necesita su COM
        return win32com.client.Dispatch("WIA.DeviceManager")

    def listar(self) -> list[Dispositivo]:
        gestor = self._com()
        lista = []
        for i in range(1, gestor.DeviceInfos.Count + 1):
            info = gestor.DeviceInfos.Item(i)
            if info.Type == TIPO_ESCANER:
                lista.append(Dispositivo(info.DeviceID, info.Properties("Name").Value))
        return lista

    def escanear(self, id: str, color: bool, dpi: int) -> Image.Image:
        gestor = self._com()
        info = next(gestor.DeviceInfos.Item(i) for i in range(1, gestor.DeviceInfos.Count + 1)
                    if gestor.DeviceInfos.Item(i).DeviceID == id)
        elemento = info.Connect().Items(1)
        for prop, valor in ((INTENCION, INTENCION_COLOR if color else INTENCION_GRISES),
                            (RESOLUCION_H, dpi), (RESOLUCION_V, dpi)):
            try:
                elemento.Properties(str(prop)).Value = valor
            except Exception:  # noqa: BLE001 — algunos drivers no aceptan todas; se usa lo que tengan
                pass
        archivo = elemento.Transfer(FORMATO_PNG)
        ruta = Path(tempfile.mkstemp(suffix=".png")[1])
        ruta.unlink()
        archivo.SaveFile(str(ruta))
        try:
            with Image.open(ruta) as img:
                img.load()
                return img.convert("RGB" if color else "L")
        finally:
            ruta.unlink(missing_ok=True)
