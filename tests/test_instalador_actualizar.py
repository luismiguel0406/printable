"""Al actualizar, el vigilante no debe volver a arrancar en medio de la copia de archivos."""
from pathlib import Path

ISS = (Path(__file__).resolve().parent.parent / "instalador" / "printable.iss").read_text(encoding="utf-8")


def test_antes_de_copiar_se_desactiva_la_tarea_del_vigilante():
    cuerpo = ISS[ISS.index("procedure DetenerPrintable;"):ISS.index("function PrepareToInstall")]
    desactivar = cuerpo.index("/DISABLE")
    assert cuerpo.index("/End") < desactivar < cuerpo.index("Stop-Process")
    assert "Printable\\Vigilante" in cuerpo


def test_al_final_se_vuelve_a_instalar_el_vigilante():
    assert ISS.index("Paso('Instalando el vigilante'") > ISS.index("procedure CurStepChanged")
