"""El panel «✨ Llenar con IA» del editor y el botón «Pasar al formulario»."""
import pytest
from django.urls import reverse

from curriculos import almacen
from curriculos import datos as D
from ia import llenar
from ia.models import ConfigIA


@pytest.fixture
def ia_lista(db):
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": True, "modelo": "gemini-3.5-flash"})


@pytest.fixture
def cv(db):
    c = almacen.crear(cliente="Ana Pérez", datos={**D.vacio(), "nombre": "Ana Pérez", "habilidades": ["Caja"]})
    almacen.agregar_texto(c, "Soy cajera, mi teléfono es 809-555-1234.")
    return c


PROPUESTA = {**D.vacio(), "nombre": "Ana María Pérez", "telefono": "809-555-1234",
             "experiencia": [{"puesto": "Cajera", "empresa": "La Sirena", "fechas": "2019 – 2023", "logros": ["Cuadre diario"]}],
             "habilidades": ["Caja", "Atención al cliente"]}


def _editor(cliente, cv):
    return cliente.get(reverse("curriculos:editar", args=[cv.pk])).content.decode()


def test_sin_ia_configurada_el_empleado_no_ve_el_boton(cliente_empleado, cv):
    assert "Llenar con IA" not in _editor(cliente_empleado, cv)


def test_sin_ia_el_dueno_ve_donde_configurarla(client, cv):
    assert reverse("documentos_ia") in _editor(client, cv)


def test_con_ia_y_textos_aparece_el_boton(cliente_empleado, cv, ia_lista):
    html = _editor(cliente_empleado, cv)
    assert "✨ Llenar con IA" in html and reverse("curriculos:ia", args=[cv.pk]) in html


def test_pedir_deja_pendiente_y_el_panel_espera(cliente_empleado, cv, ia_lista):
    html = cliente_empleado.post(reverse("curriculos:ia", args=[cv.pk])).content.decode()
    assert llenar.estado(cv.pk)["estado"] == "pendiente"
    assert "leyendo" in html and "every 2s" in html


def test_propuesta_lista_muestra_solo_lo_nuevo(cliente_empleado, cv, ia_lista):
    llenar._escribir(cv.pk, {"estado": "listo", "propuesta": PROPUESTA})
    html = cliente_empleado.get(reverse("curriculos:ia", args=[cv.pk])).content.decode()
    assert "809-555-1234" in html and "La Sirena" in html and "Atención al cliente" in html
    assert "Ana María" not in html                     # el nombre ya estaba escrito: no se propone
    assert 'name="ia_seccion" value="telefono" checked' in html
    assert reverse("curriculos:ia_aplicar", args=[cv.pk]) in html and "every 2s" not in html


def test_pasar_al_formulario_guarda_lo_escogido_y_lo_escrito(cliente_empleado, cv, ia_lista):
    llenar._escribir(cv.pk, {"estado": "listo", "propuesta": PROPUESTA})
    r = cliente_empleado.post(reverse("curriculos:ia_aplicar", args=[cv.pk]), {
        "nombre": "Ana Pérez", "puesto": "Cajera principal", "habilidades": "Caja",
        "ia_seccion": ["telefono", "experiencia", "habilidades"], "plantilla": "clasica"})
    assert r.status_code == 302
    d = almacen.obtener(cv.pk).datos
    assert d["puesto"] == "Cajera principal"                      # lo que el empleado escribió sin guardar
    assert d["telefono"] == "809-555-1234" and d["experiencia"][0]["empresa"] == "La Sirena"
    assert d["habilidades"] == ["Caja", "Atención al cliente"] and d["nombre"] == "Ana Pérez"
    assert llenar.estado(cv.pk) is None


def test_descartar(cliente_empleado, cv, ia_lista):
    llenar._escribir(cv.pk, {"estado": "listo", "propuesta": PROPUESTA})
    html = cliente_empleado.post(reverse("curriculos:ia_descartar", args=[cv.pk])).content.decode()
    assert llenar.estado(cv.pk) is None and "✨ Llenar con IA" in html


def test_el_panel_de_audios_refresca_el_boton_de_ia(cliente_empleado, cv, ia_lista):
    html = cliente_empleado.get(reverse("curriculos:audios", args=[cv.pk])).content.decode()
    assert 'id="panel-ia" hx-swap-oob="true"' in html and "✨ Llenar con IA" in html
    assert html.count('id="panel-ia"') == 1
    assert _editor(cliente_empleado, cv).count('id="panel-ia"') == 1
