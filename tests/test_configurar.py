from pathlib import Path

from instalador.clawpdf import GUID_PRINTABLE, RAIZ_REGISTRO, valores_registro
from instalador.configurar import comando_colas, es_impresora_real


def test_valores_registro_usuario_nuevo():
    """Sin configuración previa: perfil propio de Printable en 0 y versión para que clawPDF no la reinicie."""
    v = valores_registro(Path(r"C:\ProgramData\Printable\entrada"))
    assert RAIZ_REGISTRO == r"Software\clawSoft\clawPDF\Settings"
    assert v["ApplicationProperties"] == {"ApplicationVersion": "90", "SettingsVersion": "5"}
    assert v["ConversionProfiles"] == {"numClasses": "1"}
    perfil = v[r"ConversionProfiles\0"]
    assert perfil["Guid"] == GUID_PRINTABLE and perfil["Name"] == "Printable"
    assert perfil["FileNameTemplate"] == "<Title>_<DateTime:yyyyMMddHHmmss>"
    assert perfil["OpenViewer"] == "False" and perfil["ShowProgress"] == "False"
    assert perfil["SkipPrintDialog"] == "True" and perfil["OutputFormat"] == "Pdf"
    auto = v[r"ConversionProfiles\0\AutoSave"]
    assert auto["Enabled"] == "True" and auto["EnsureUniqueFilenames"] == "True"
    # clawPDF guarda la ruta «escapada» (cada \ doble) y la desescapa al leer
    assert auto["TargetDirectory"] == "C:\\\\ProgramData\\\\Printable\\\\entrada\\\\"
    assert v[r"ApplicationSettings\PrinterMappings"] == {"numClasses": "1"}
    assert v[r"ApplicationSettings\PrinterMappings\0"] == {"PrinterName": "Printable", "ProfileGuid": GUID_PRINTABLE}


def test_valores_registro_no_toca_perfiles_ni_impresoras_de_otros():
    """Con clawPDF ya en uso (p. ej. por CyberPlanet) se agrega al final y no se pisa el perfil predeterminado."""
    v = valores_registro(Path(r"C:\d\entrada"), perfiles=["DefaultGuid", "OtroGuid"], mapeos=["clawPDF"])
    assert v["ConversionProfiles"] == {"numClasses": "3"}
    assert r"ConversionProfiles\0" not in v and v[r"ConversionProfiles\2"]["Guid"] == GUID_PRINTABLE
    assert v[r"ApplicationSettings\PrinterMappings"] == {"numClasses": "2"}
    assert v[r"ApplicationSettings\PrinterMappings\1"]["PrinterName"] == "Printable"


def test_valores_registro_reusa_lo_de_printable():
    v = valores_registro(Path(r"C:\d\entrada"), perfiles=["DefaultGuid", GUID_PRINTABLE], mapeos=["Printable", "clawPDF"])
    assert v["ConversionProfiles"] == {"numClasses": "2"} and r"ConversionProfiles\1\AutoSave" in v
    assert v[r"ApplicationSettings\PrinterMappings"] == {"numClasses": "2"}
    assert v[r"ApplicationSettings\PrinterMappings\0"]["PrinterName"] == "Printable"


def test_comando_colas():
    assert comando_colas("HP DeskJet 2700") == [
        "rundll32.exe", "printui.dll,PrintUIEntry", "/Xs", "/n", "HP DeskJet 2700", "attributes", "+queued"]


def test_impresoras_reales():
    assert es_impresora_real("EPSON L355 Series") and es_impresora_real("HP DeskJet 2700")
    assert not es_impresora_real("Printable") and not es_impresora_real("Microsoft Print to PDF")
    assert not es_impresora_real("clawPDF") and not es_impresora_real("Fax")


def test_xml_tarea_corre_como_system_y_se_repite():
    import xml.etree.ElementTree as ET

    from instalador.configurar import xml_tarea

    texto = xml_tarea(Path(r"C:\Program Files\Printable\python"), Path(r"C:\Program Files\Printable\app"))
    ET.fromstring(texto.encode("utf-16"))  # debe ser XML válido (Task Scheduler lo pide en UTF-16)
    assert "<UserId>S-1-5-18</UserId>" in texto and "<Interval>PT5M</Interval>" in texto
    assert "<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>" in texto
    assert "<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>" in texto and "<BootTrigger>" in texto
    assert r"C:\Program Files\Printable\python\pythonw.exe" in texto
    assert r"&quot;C:\Program Files\Printable\app\vigilante_servicio.py&quot;" in texto


def test_comando_permisos_usuarios_modificar():
    from instalador.configurar import comando_permisos

    assert comando_permisos(Path(r"C:\ProgramData\Printable")) == [
        "icacls", r"C:\ProgramData\Printable", "/grant", "*S-1-5-32-545:(OI)(CI)M", "/T", "/C", "/Q"]


def test_comando_registro():
    from instalador.configurar import comando_registro

    assert comando_registro() == ["wevtutil", "sl", "Microsoft-Windows-PrintService/Operational", "/e:true"]


def test_comandos_vigilante_y_quitar():
    from instalador.configurar import TAREA, comandos_quitar, comandos_vigilante

    assert TAREA == r"Printable\Vigilante"
    crear, correr = comandos_vigilante(Path("t.xml"))
    assert crear == ["schtasks", "/Create", "/TN", TAREA, "/XML", "t.xml", "/F"]
    assert correr == ["schtasks", "/Run", "/TN", TAREA]
    assert comandos_quitar() == [["schtasks", "/End", "/TN", TAREA], ["schtasks", "/Delete", "/TN", TAREA, "/F"]]


def test_recordar_predeterminada_guarda_la_anterior(tmp_path):
    from instalador.configurar import recordar_predeterminada

    archivo = tmp_path / "predeterminada_anterior.txt"
    recordar_predeterminada("EPSON L355 Series", archivo)
    recordar_predeterminada("Printable", archivo)  # al iniciar sesión otra vez ya es Printable: no pisa
    recordar_predeterminada(None, archivo)
    recordar_predeterminada("clawPDF", archivo)  # el MSI de clawPDF tampoco pisa la real
    assert archivo.read_text(encoding="utf-8") == "EPSON L355 Series"


def test_elegir_predeterminada_al_desinstalar():
    from instalador.configurar import elegir_predeterminada

    impresoras = ["Microsoft Print to PDF", "HP DeskJet 2130", "EPSON L355 Series", "Printable"]
    assert elegir_predeterminada("EPSON L355 Series", impresoras) == "EPSON L355 Series"
    assert elegir_predeterminada("Impresora que ya no existe", impresoras) == "HP DeskJet 2130"
    assert elegir_predeterminada(None, ["Printable", "Microsoft Print to PDF"]) is None
    # el MSI de clawPDF puede dejar «clawPDF» como predeterminada justo antes de recordarla
    assert elegir_predeterminada("clawPDF", impresoras + ["clawPDF"]) == "HP DeskJet 2130"


def test_comando_quitar_impresora_printable():
    from pathlib import Path as P

    from instalador.configurar import comando_quitar_impresora

    assert comando_quitar_impresora(P(r"C:\clawPDF\SetupHelper.exe")) == [
        r"C:\clawPDF\SetupHelper.exe", "/Printer=Remove", "/Name=Printable"]
    assert comando_quitar_impresora(None) == [
        "rundll32", "printui.dll,PrintUIEntry", "/dl", "/n", "Printable", "/q"]


def test_ajustar_carta_fija_el_papel_letter():
    from types import SimpleNamespace

    from instalador.configurar import DM_FORMNAME, DM_PAPERLENGTH, DM_PAPERSIZE, DM_PAPERWIDTH, ajustar_carta

    dm = SimpleNamespace(PaperSize=8, Fields=DM_PAPERLENGTH | DM_PAPERWIDTH | 0x1, FormName="A3")  # A3 y medidas propias
    ajustar_carta(dm)
    assert dm.PaperSize == 1 and dm.FormName == "Letter"
    assert dm.Fields & DM_PAPERSIZE and dm.Fields & DM_FORMNAME and dm.Fields & 0x1
    assert not dm.Fields & DM_PAPERLENGTH and not dm.Fields & DM_PAPERWIDTH


def test_registro_pide_a_windows_anotar_el_nombre_del_documento():
    """Desde una actualización de seguridad Windows anota «Print Document» salvo que esta política esté activa."""
    from instalador.configurar import comandos_registro

    cmds = comandos_registro()
    assert ["wevtutil", "sl", "Microsoft-Windows-PrintService/Operational", "/e:true"] in cmds
    assert ["reg", "add", r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers", "/v", "ShowJobTitleInEventLogs",
            "/t", "REG_DWORD", "/d", "1", "/f"] in cmds


def test_permisos_tambien_en_la_carpeta_de_documentos(monkeypatch, tmp_path):
    from instalador import configurar
    monkeypatch.setenv("PUBLIC", str(tmp_path / "Public"))
    monkeypatch.setenv("PRINTABLE_DATOS", str(tmp_path / "datos"))
    hechos = []
    monkeypatch.setattr(configurar, "_ejecutar", lambda c, **k: hechos.append(c))
    configurar.permisos()
    documentos = tmp_path / "Public" / "Documents" / "Printable"
    assert documentos.is_dir()
    assert configurar.comando_permisos(documentos) in hechos
    assert configurar.comandos_permisos_datos(tmp_path / "datos")[0] in hechos
