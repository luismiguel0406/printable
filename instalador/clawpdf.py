"""Configuración de clawPDF para Printable (formato de registro de clawPDF 0.9, igual que PDFCreator).

Detalles de clawPDF que importan (src/clawPDF/Helper/SettingsHelper.cs):
- Si ApplicationProperties\\ApplicationVersion falta o es < 90, descarta TODO y carga valores de
  fábrica (autoguardado apagado: sale la ventana de clawPDF).
- Los perfiles se leen de ConversionProfiles\\0..numClasses-1 y las impresoras de PrinterMappings.
- Las rutas se guardan «escapadas»: cada \\ va doble.

Printable usa su propio perfil y su propia entrada en PrinterMappings, al final de las listas, para
no tocar el perfil predeterminado ni otras impresoras clawPDF (por ejemplo, las que use CyberPlanet).
"""

from pathlib import PureWindowsPath

RAIZ_REGISTRO = r"Software\clawSoft\clawPDF\Settings"
NOMBRE_IMPRESORA = "Printable"
GUID_PRINTABLE = "PrintableGuid"
VERSION_APLICACION = "90"
VERSION_AJUSTES = "5"


def escapar(texto: str) -> str:
    return texto.replace("\\", "\\\\")


def valores_registro(carpeta_entrada, perfiles: list[str] | None = None,
                     mapeos: list[str] | None = None) -> dict[str, dict[str, str]]:
    """Subclave (relativa a RAIZ_REGISTRO) → valores de texto a escribir en HKCU.

    perfiles: Guid de los perfiles que ya tiene clawPDF, en orden. mapeos: PrinterName de cada mapeo.
    """
    perfiles, mapeos = list(perfiles or []), list(mapeos or [])
    i_perfil = perfiles.index(GUID_PRINTABLE) if GUID_PRINTABLE in perfiles else len(perfiles)
    i_mapeo = mapeos.index(NOMBRE_IMPRESORA) if NOMBRE_IMPRESORA in mapeos else len(mapeos)
    destino = str(PureWindowsPath(carpeta_entrada))
    if not destino.endswith("\\"):
        destino += "\\"  # clawPDF espera la barra final
    return {
        "ApplicationProperties": {"ApplicationVersion": VERSION_APLICACION, "SettingsVersion": VERSION_AJUSTES},
        "ConversionProfiles": {"numClasses": str(max(len(perfiles), i_perfil + 1))},
        rf"ConversionProfiles\{i_perfil}": {
            "Guid": GUID_PRINTABLE,
            "Name": "Printable",
            "FileNameTemplate": "<Title>_<DateTime:yyyyMMddHHmmss>",
            "OutputFormat": "Pdf",
            "OpenViewer": "False",
            "ShowProgress": "False",
            "SkipPrintDialog": "True",
        },
        rf"ConversionProfiles\{i_perfil}\AutoSave": {
            "Enabled": "True",
            "TargetDirectory": escapar(destino),
            "EnsureUniqueFilenames": "True",
        },
        r"ApplicationSettings\PrinterMappings": {"numClasses": str(max(len(mapeos), i_mapeo + 1))},
        rf"ApplicationSettings\PrinterMappings\{i_mapeo}": {
            "PrinterName": NOMBRE_IMPRESORA,
            "ProfileGuid": GUID_PRINTABLE,
        },
    }
