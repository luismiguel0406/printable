import pytest
from django.urls import reverse

from respaldo import copiar, tareas
from respaldo.models import ConfigRespaldo

URL = "respaldo:inicio"


@pytest.fixture(autouse=True)
def sitio(settings, tmp_path, monkeypatch):
    settings.DATOS_DIR = tmp_path / "datos"
    settings.MEDIA_ROOT = tmp_path / "datos" / "media"
    settings.MEDIA_ROOT.mkdir(parents=True)
    (tmp_path / "usb").mkdir()
    monkeypatch.setattr(tareas, "lanzar", lambda que, f, *a: f(*a) or True)     # sin hilos en las pruebas


def test_solo_el_dueno(cliente_empleado):
    assert cliente_empleado.get(reverse(URL)).status_code == 403
    assert cliente_empleado.post(reverse(URL), {"accion": "ahora"}).status_code == 403


def test_configurar_hace_el_primer_respaldo(client, tmp_path):
    r = client.post(reverse(URL), {"accion": "guardar", "ruta": str(tmp_path / "usb"), "hora": "20:30"}, follow=True)
    c = ConfigRespaldo.cargar()
    assert c.hora.hour == 20 and c.ultimo_ok
    html = r.content.decode()
    assert "Último respaldo" in html and "mismo disco" in html       # tmp está en el mismo disco: avisa


def test_ruta_mala_no_borra_la_que_habia(client, tmp_path):
    client.post(reverse(URL), {"accion": "guardar", "ruta": str(tmp_path / "usb"), "hora": "20:30"})
    antes = ConfigRespaldo.cargar().ruta
    r = client.post(reverse(URL), {"accion": "guardar", "ruta": str(tmp_path / "nada"), "hora": "20:30"})
    assert "No encuentro" in r.content.decode() and ConfigRespaldo.cargar().ruta == antes


def test_restaurar_pide_escribir_la_palabra(client, tmp_path, monkeypatch):
    from respaldo import restaurar
    llamado = []
    monkeypatch.setattr(restaurar, "restaurar", lambda n: llamado.append(n))
    client.post(reverse(URL), {"accion": "guardar", "ruta": str(tmp_path / "usb"), "hora": "20:30"})
    n = restaurar.disponibles(ConfigRespaldo.cargar())[0]["archivo"]
    client.post(reverse(URL), {"accion": "restaurar", "archivo": n, "confirmar": "si"})
    assert llamado == []
    client.post(reverse(URL), {"accion": "restaurar", "archivo": n, "confirmar": "restaurar"})
    assert llamado == [n]


def test_avance_sin_sesion_solo_dice_si_sigue(db, cliente_anonimo):
    assert cliente_anonimo.get(reverse("respaldo:avance")).json() == {"en_curso": False}


def test_enlaces(client):
    u = reverse(URL)
    assert u in client.get(reverse("documentos")).content.decode()
    assert u in client.get(reverse("trabajos:por_dia")).content.decode()


def test_pc_nueva_avisa_que_hay_un_respaldo_y_no_lo_toca(client, tmp_path):
    datos = {"accion": "guardar", "ruta": str(tmp_path / "usb"), "hora": "20:30"}
    client.post(reverse(URL), datos)
    ConfigRespaldo.objects.all().delete()
    html = client.post(reverse(URL), datos, follow=True).content.decode()
    assert ConfigRespaldo.cargar().ultimo_ok is None and "ya tiene un respaldo" in html
