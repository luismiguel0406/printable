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


def test_al_actualizar_desde_printable_se_vuelve_a_abrir_solo():
    iss = Path(__file__).resolve().parent.parent.joinpath("instalador", "printable.iss").read_text(encoding="utf-8")
    assert "{param:ACTUALIZAR|0}" in iss
    trozo = iss[iss.index("{param:ACTUALIZAR|0}"):]
    assert "ExecAsOriginalUser" in trozo and "lanzador.py" in trozo and "ewNoWait" in trozo


def test_el_instalador_lleva_su_version():
    ps1 = Path(__file__).resolve().parent.parent.joinpath("instalador", "construir.ps1").read_text(encoding="utf-8")
    assert r"app\VERSION" in ps1
