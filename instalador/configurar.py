"""Pasos de sistema del instalador. Se ejecuta con el Python incluido:

  python.exe instalador\\configurar.py datos       crea carpetas y prepara la base
  python.exe instalador\\configurar.py impresora   crea la impresora Printable (como administrador)
  python.exe instalador\\configurar.py clawpdf     autoguardado + predeterminada (como el usuario)
  python.exe instalador\\configurar.py colas       «iniciar al terminar la cola» en impresoras reales
  python.exe instalador\\configurar.py permisos    todos los usuarios pueden escribir en los datos
  python.exe instalador\\configurar.py registro    activa el registro de impresiones de Windows
  python.exe instalador\\configurar.py vigilante   tarea «Printable\\Vigilante» que corre como SYSTEM
  python.exe instalador\\configurar.py quitar      al desinstalar: quita la tarea y la impresora Printable y devuelve la predeterminada
  python.exe instalador\\configurar.py verificar   muestra el estado en JSON (código 1 si falta algo)
"""

import json
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from config.protegido import CARPETA, comandos_proteger  # noqa: E402
from instalador.clawpdf import GUID_PRINTABLE, NOMBRE_IMPRESORA, RAIZ_REGISTRO, valores_registro  # noqa: E402

VIRTUALES = ["printable", "microsoft print to pdf", "microsoft xps document writer", "onenote", "fax", "clawpdf"]
TAREA = r"Printable\Vigilante"
REGISTRO_IMPRESION = "Microsoft-Windows-PrintService/Operational"
USUARIOS = "*S-1-5-32-545"  # grupo Usuarios, con SID para que funcione en Windows en cualquier idioma
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CLAWPDF_DIRS = [Path(r"C:\Program Files\clawPDF"), Path(r"C:\Program Files (x86)\clawPDF")]


def carpeta_datos() -> Path:
    return Path(os.environ.get("PRINTABLE_DATOS") or Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Printable")


def es_impresora_real(nombre: str) -> bool:
    n = nombre.lower()
    return not any(v in n for v in VIRTUALES)


def comando_colas(nombre: str) -> list[str]:
    return ["rundll32.exe", "printui.dll,PrintUIEntry", "/Xs", "/n", nombre, "attributes", "+queued"]


def _impresoras() -> list[str]:
    import win32print

    return [p[2] for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)]


def datos() -> None:
    d = carpeta_datos()
    for sub in ["", "media", "entrada", "entrada/rechazados", "logs"]:
        (d / sub).mkdir(parents=True, exist_ok=True)
    os.environ["PRINTABLE_DATOS"] = str(d)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django

    django.setup()
    from django.core.management import call_command

    call_command("migrate", interactive=False, verbosity=0)
    print(f"Datos listos en {d}")
    _recordar_predeterminada_actual()  # antes de que el MSI de clawPDF la cambie


def _setuphelper() -> Path | None:
    for base in CLAWPDF_DIRS:
        if (base / "SetupHelper.exe").exists():
            return base / "SetupHelper.exe"
    return None


def impresora() -> None:
    if NOMBRE_IMPRESORA not in _impresoras():
        ayudante = _setuphelper()
        if ayudante is None:
            raise SystemExit("No se encontró clawPDF (SetupHelper.exe). ¿Se instaló?")
        subprocess.run([str(ayudante), "/Printer=Add", f"/Name={NOMBRE_IMPRESORA}"], check=True, timeout=120)
    if NOMBRE_IMPRESORA not in _impresoras():
        raise SystemExit("clawPDF no creó la impresora Printable")
    _carta(por_usuario=False)
    print("Impresora Printable lista")


def _carta(por_usuario: bool) -> None:
    try:
        printable_en_carta(por_usuario)
    except Exception as e:  # noqa: BLE001 — no impide instalar; se puede cambiar a mano
        print("No se pudo poner Printable en papel Carta:", e)


ARCHIVO_PREDETERMINADA = "predeterminada_anterior.txt"

# DEVMODE (wingdi.h)
DMPAPER_LETTER = 1
DM_PAPERSIZE, DM_PAPERLENGTH, DM_PAPERWIDTH, DM_FORMNAME = 0x2, 0x4, 0x8, 0x10000


def ajustar_carta(dm) -> None:
    """Deja un DEVMODE en papel Carta: si no, Word imprime a «Printable» en el papel por defecto de
    Windows (A4/A3 según la región) y el PDF llega con la carta chica dentro de una hoja más grande."""
    dm.PaperSize = DMPAPER_LETTER
    dm.FormName = "Letter"
    dm.Fields = (dm.Fields | DM_PAPERSIZE | DM_FORMNAME) & ~(DM_PAPERLENGTH | DM_PAPERWIDTH)


def printable_en_carta(por_usuario: bool) -> None:
    """Papel Carta en «Printable»: global (administrador) o en las preferencias de este usuario."""
    import win32print

    acceso = win32print.PRINTER_ALL_ACCESS if not por_usuario else win32print.PRINTER_ACCESS_USE
    h = win32print.OpenPrinter(NOMBRE_IMPRESORA, {"DesiredAccess": acceso})
    try:
        nivel = 9 if por_usuario else 2
        info = win32print.GetPrinter(h, nivel)
        dm = info.get("pDevMode") or win32print.GetPrinter(h, 2)["pDevMode"]
        ajustar_carta(dm)
        # El driver valida y completa el DEVMODE (DM_IN_BUFFER | DM_OUT_BUFFER); lo modifica en su lugar.
        win32print.DocumentProperties(None, h, NOMBRE_IMPRESORA, dm, dm, 2 | 8)
        if por_usuario:
            win32print.SetPrinter(h, 9, {"pDevMode": dm}, 0)
        else:
            info["pDevMode"] = dm
            win32print.SetPrinter(h, 2, info, 0)
        print("Printable en papel Carta", "(este usuario)" if por_usuario else "(todos)")
    finally:
        win32print.ClosePrinter(h)


def _recordar_predeterminada_actual() -> None:
    try:
        import win32print

        recordar_predeterminada(win32print.GetDefaultPrinter(), carpeta_datos() / ARCHIVO_PREDETERMINADA)
    except Exception as e:  # noqa: BLE001 — sin predeterminada o sin permiso: no impide instalar
        print("No se pudo recordar la predeterminada:", e)


def recordar_predeterminada(actual: str | None, archivo: Path) -> None:
    """Guarda la predeterminada que había antes de Printable, para devolverla al desinstalar."""
    if actual and es_impresora_real(actual):
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(actual, encoding="utf-8")


def elegir_predeterminada(guardada: str | None, impresoras: list[str]) -> str | None:
    if guardada and guardada in impresoras and es_impresora_real(guardada):
        return guardada
    return next((n for n in impresoras if es_impresora_real(n)), None)


def comando_quitar_impresora(ayudante: Path | None) -> list[str]:
    if ayudante is not None:
        return [str(ayudante), "/Printer=Remove", f"/Name={NOMBRE_IMPRESORA}"]
    return ["rundll32", "printui.dll,PrintUIEntry", "/dl", "/n", NOMBRE_IMPRESORA, "/q"]


def _lista_registro(ruta: str, valor: str) -> list[str]:
    """Lee una lista de clawPDF (numClasses y los elementos 0..n-1 bajo `ruta`) y devuelve `valor` de cada uno."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RAIZ_REGISTRO + "\\" + ruta) as clave:
            n = int(winreg.QueryValueEx(clave, "numClasses")[0])
    except (OSError, ValueError):
        return []
    elementos = []
    for i in range(n):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{RAIZ_REGISTRO}\\{ruta}\\{i}") as clave:
                elementos.append(str(winreg.QueryValueEx(clave, valor)[0]))
        except OSError:
            elementos.append("")
    return elementos


def clawpdf() -> None:
    import winreg

    perfiles = _lista_registro("ConversionProfiles", "Guid")
    mapeos = _lista_registro(r"ApplicationSettings\PrinterMappings", "PrinterName")
    for sub, valores in valores_registro(carpeta_datos() / "entrada", perfiles, mapeos).items():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RAIZ_REGISTRO + "\\" + sub) as clave:
            for nombre, valor in valores.items():
                winreg.SetValueEx(clave, nombre, 0, winreg.REG_SZ, valor)

    # Impresora predeterminada (por usuario) y sin que Windows la cambie sola.
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Windows") as clave:
        winreg.SetValueEx(clave, "LegacyDefaultPrinterMode", 0, winreg.REG_DWORD, 1)
    import win32print

    _recordar_predeterminada_actual()
    win32print.SetDefaultPrinter(NOMBRE_IMPRESORA)
    _carta(por_usuario=True)
    print("clawPDF configurado")


def colas() -> None:
    for nombre in _impresoras():
        if es_impresora_real(nombre):
            r = subprocess.run(comando_colas(nombre), timeout=60)
            print(f"{nombre}: {'ok' if r.returncode == 0 else 'no se pudo'}")


def comando_permisos(datos: Path) -> list[str]:
    return ["icacls", str(datos), "/grant", f"{USUARIOS}:(OI)(CI)M", "/T", "/C", "/Q"]


def comandos_permisos_datos(datos: Path) -> list[list[str]]:
    """Todos escriben en los datos, menos en la carpeta de las claves (por eso no se usa /T sobre la carpeta entera)."""
    comandos = [["icacls", str(datos), "/grant", f"{USUARIOS}:(OI)(CI)M", "/C", "/Q"]]
    for hijo in sorted(datos.iterdir()):
        if hijo.is_dir() and hijo.name.lower() != CARPETA:
            comandos.append(comando_permisos(hijo))
        elif not hijo.is_dir():
            comandos.append(["icacls", str(hijo), "/grant", f"{USUARIOS}:M", "/C", "/Q"])
    return comandos


POLITICA_NOMBRES = r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers"


def comando_registro() -> list[str]:
    return ["wevtutil", "sl", REGISTRO_IMPRESION, "/e:true"]


def comandos_registro() -> list[list[str]]:
    """Activa el registro de impresiones y pide a Windows anotar el nombre del documento
    (tras una actualización de seguridad anota «Print Document» salvo que esta política esté activa)."""
    return [
        comando_registro(),
        ["reg", "add", POLITICA_NOMBRES, "/v", "ShowJobTitleInEventLogs", "/t", "REG_DWORD", "/d", "1", "/f"],
    ]


def xml_tarea(python_dir: Path, app_dir: Path) -> str:
    from pathlib import PureWindowsPath
    from xml.sax.saxutils import escape

    python_dir, app_dir = PureWindowsPath(python_dir), PureWindowsPath(app_dir)

    plantilla = (Path(__file__).resolve().parent / "tarea_vigilante.xml.tpl").read_text(encoding="utf-8")
    return plantilla.format(
        pythonw=escape(str(python_dir / "pythonw.exe")),
        argumentos=escape(f'"{app_dir / "vigilante_servicio.py"}"', {'"': "&quot;"}),
        app=escape(str(app_dir)),
    )


def comandos_vigilante(xml_path: Path) -> list[list[str]]:
    return [["schtasks", "/Create", "/TN", TAREA, "/XML", str(xml_path), "/F"], ["schtasks", "/Run", "/TN", TAREA]]


def comandos_quitar() -> list[list[str]]:
    return [["schtasks", "/End", "/TN", TAREA], ["schtasks", "/Delete", "/TN", TAREA, "/F"]]


def _ejecutar(comando: list[str], obligatorio: bool = True) -> int:
    r = subprocess.run(comando, capture_output=True, text=True, timeout=120, creationflags=SIN_VENTANA)
    print(" ".join(comando), "->", r.returncode, (r.stdout + r.stderr).strip()[:300])
    if obligatorio and r.returncode != 0:
        raise SystemExit(r.returncode)
    return r.returncode


def carpeta_documentos() -> Path:
    """Currículums y cartas (la carpeta por defecto de Printable: Documentos públicos\\Printable)."""
    return Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Documents" / "Printable"


def permisos() -> None:
    datos_ = carpeta_datos()
    protegido = datos_ / CARPETA
    protegido.mkdir(parents=True, exist_ok=True)  # la crea el instalador: así ningún usuario queda como su dueño
    for comando in comandos_proteger(protegido):
        _ejecutar(comando)
    for i, comando in enumerate(comandos_permisos_datos(datos_)):
        _ejecutar(comando, obligatorio=i == 0)  # un archivo en uso no detiene la instalación
    documentos = carpeta_documentos()
    documentos.mkdir(parents=True, exist_ok=True)
    _ejecutar(comando_permisos(documentos))


def registro() -> None:
    principal, politica = comandos_registro()
    _ejecutar(principal)
    _ejecutar(politica, obligatorio=False)


def vigilante() -> None:
    import tempfile

    xml = Path(tempfile.gettempdir()) / "printable_vigilante.xml"
    xml.write_text(xml_tarea(Path(sys.executable).parent, RAIZ), encoding="utf-16")
    for comando in comandos_vigilante(xml):
        _ejecutar(comando)
    xml.unlink(missing_ok=True)


def quitar() -> None:
    """Al desinstalar: deja las impresoras como estaban antes de Printable."""
    for comando in comandos_quitar():
        _ejecutar(comando, obligatorio=False)
    if NOMBRE_IMPRESORA in _impresoras():
        _ejecutar(comando_quitar_impresora(_setuphelper()), obligatorio=False)
    archivo = carpeta_datos() / ARCHIVO_PREDETERMINADA
    guardada = archivo.read_text(encoding="utf-8").strip() if archivo.exists() else None
    destino = elegir_predeterminada(guardada, _impresoras())
    if destino:
        import win32print

        try:
            win32print.SetDefaultPrinter(destino)
            print("Predeterminada:", destino)
        except Exception as e:  # noqa: BLE001
            print("No se pudo poner la predeterminada:", e)


def verificar() -> int:
    estado = {"datos": carpeta_datos().is_dir(), "impresora_printable": False, "autoguardado": False,
              "carpeta_autoguardado": None, "predeterminada": None}
    try:
        import win32print
        import winreg

        estado["impresora_printable"] = NOMBRE_IMPRESORA in _impresoras()
        estado["predeterminada"] = win32print.GetDefaultPrinter()
        perfiles = _lista_registro("ConversionProfiles", "Guid")
        i = perfiles.index(GUID_PRINTABLE) if GUID_PRINTABLE in perfiles else -1
        estado["perfil_printable"] = i
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RAIZ_REGISTRO + rf"\ConversionProfiles\{i}\AutoSave") as clave:
            estado["autoguardado"] = winreg.QueryValueEx(clave, "Enabled")[0] == "True"
            estado["carpeta_autoguardado"] = winreg.QueryValueEx(clave, "TargetDirectory")[0]
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RAIZ_REGISTRO + r"\ApplicationProperties") as clave:
            estado["version_clawpdf"] = winreg.QueryValueEx(clave, "ApplicationVersion")[0]
    except Exception as e:  # noqa: BLE001
        estado["error"] = str(e)
    try:
        estado["vigilante"] = subprocess.run(["schtasks", "/Query", "/TN", TAREA], capture_output=True,
                                             creationflags=SIN_VENTANA).returncode == 0
        salida = subprocess.run(["wevtutil", "gl", REGISTRO_IMPRESION], capture_output=True, text=True,
                                creationflags=SIN_VENTANA).stdout
        estado["registro_impresion"] = "enabled: true" in salida.lower()
    except OSError as e:
        estado["vigilante"] = estado["registro_impresion"] = False
        estado["error_vigilante"] = str(e)
    print(json.dumps(estado, ensure_ascii=False, indent=2))
    ok = (estado["datos"] and estado["impresora_printable"] and estado["autoguardado"]
          and estado["vigilante"] and estado["registro_impresion"])
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    pasos = {"datos": datos, "impresora": impresora, "clawpdf": clawpdf, "colas": colas,
             "permisos": permisos, "registro": registro, "vigilante": vigilante, "quitar": quitar}
    if not argv or argv[0] not in [*pasos, "verificar"]:
        print(__doc__)
        return 2
    if argv[0] == "verificar":
        return verificar()
    pasos[argv[0]]()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
