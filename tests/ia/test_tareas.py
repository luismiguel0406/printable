"""Lo que hace el vigilante con la IA cada pocos segundos."""
import pytest

from cuadre import secreto
from ia import gemini, llenar, tareas
from ia.models import ConfigIA


@pytest.fixture
def datos(settings, tmp_path):
    settings.DATOS_DIR = tmp_path
    return tmp_path


def test_absorbe_la_clave_y_pide_la_prueba(db, datos, monkeypatch):
    monkeypatch.setattr(gemini, "elegir_modelo", lambda clave, http=None: "gemini-3.5-flash")
    secreto.guardar_pendiente(" AIza  clave ", nombre="gemini")
    tareas.tick(proteger=lambda c: None)
    c = ConfigIA.cargar()
    assert c.clave_guardada and secreto.leer("gemini") == "AIzaclave"
    assert not (datos / "gemini_pendiente.txt").exists()
    assert c.modelo == "gemini-3.5-flash" and "Conectado" in c.prueba_resultado and not c.prueba_pedida
    assert ConfigIA.objects.values_list("modelo", flat=True).get() == "gemini-3.5-flash"


def test_clave_mala_queda_anotada_sin_modelo(db, datos, monkeypatch):
    def mala(clave, http=None):
        raise gemini.ErrorIA("Gemini no aceptó la clave. Revísala en Documentos → IA (Gemini).", True)
    monkeypatch.setattr(gemini, "elegir_modelo", mala)
    secreto.guardar_pendiente("mala", nombre="gemini")
    tareas.tick(proteger=lambda c: None)
    c = ConfigIA.cargar()
    assert c.clave_guardada and c.modelo == "" and "no aceptó" in c.prueba_resultado


def test_borrar_la_clave(db, datos):
    secreto.guardar_pendiente("", nombre="gemini")
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": True, "modelo": "m"})
    tareas.tick(proteger=lambda c: None)
    c = ConfigIA.cargar()
    assert not c.clave_guardada and c.modelo == "" and secreto.leer("gemini") is None


def test_probar_conexion_a_pedido(db, datos, monkeypatch):
    monkeypatch.setattr(secreto, "leer", lambda nombre="correo": "CLAVE")
    monkeypatch.setattr(gemini, "elegir_modelo", lambda clave, http=None: "gemini-4-flash")
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": True, "prueba_pedida": True})
    tareas.tick(proteger=lambda c: None)
    assert ConfigIA.cargar().modelo == "gemini-4-flash"


def test_sin_clave_no_transcribe_ni_llena(db, datos, monkeypatch):
    llamado = []
    monkeypatch.setattr(llenar, "procesar", lambda *a: llamado.append(1))
    tareas.tick(proteger=lambda c: None)
    assert not llamado


def test_con_clave_llena_lo_pedido(db, datos, monkeypatch):
    monkeypatch.setattr(secreto, "leer", lambda nombre="correo": "CLAVE")
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": True, "modelo": "m"})
    llamado = []
    monkeypatch.setattr(llenar, "procesar", lambda clave, modelo: llamado.append((clave, modelo)) or 0)
    tareas.tick(proteger=lambda c: None)
    assert llamado == [("CLAVE", "m")]
