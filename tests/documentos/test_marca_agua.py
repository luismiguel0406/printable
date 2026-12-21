"""La vista previa de un currículum o una carta sin cobrar lleva «VISTA PREVIA — SIN COBRAR» encima."""
from decimal import Decimal

import pytest
from django.urls import reverse

from cartas.models import ConfigCartas
from curriculos.models import ConfigCurriculos
from documentos.marca import ID, marcar
from tests.almacenes import ultima_carta, unico_cv
from tests.cartas.test_views import POST as CARTA
from tests.curriculos.test_curriculos import POST as CV

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def precios(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    ConfigCurriculos.objects.update_or_create(pk=1, defaults={"precio_hacer": Decimal("300"), "precio_actualizar": Decimal("150")})
    ConfigCartas.objects.update_or_create(pk=1, defaults={"precio": Decimal("200")})


def test_marcar_agrega_la_capa_una_sola_vez():
    html = marcar("<html><body><p>Hola</p></body></html>")
    assert html.count(f'id="{ID}"') == 1 and "SIN COBRAR" in html and html.index(ID) < html.index("</body>")
    assert "pointer-events:none" in html and marcar(html) == html
    assert f'id="{ID}"' in marcar("<p>sin body</p>")


def _vista_cv(cliente, cod=""):
    return cliente.post(reverse("curriculos:vista"), {**CV, "cv": cod}).content.decode()


def test_cv_nuevo_lleva_marca(cliente_empleado):
    assert f'id="{ID}"' in _vista_cv(cliente_empleado)


def test_cv_cobrado_sin_marca_y_editado_otro_dia_vuelve(cliente_empleado):
    from datetime import timedelta

    from django.utils import timezone

    from curriculos.models import CobroCurriculum
    cliente_empleado.post(reverse("curriculos:nuevo"), CV)
    cv = unico_cv()
    assert f'id="{ID}"' in _vista_cv(cliente_empleado, cv.pk)
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), CV)
    assert f'id="{ID}"' not in _vista_cv(cliente_empleado, cv.pk)
    CobroCurriculum.objects.update(fecha=timezone.now() - timedelta(days=3))   # otro día…
    cliente_empleado.post(reverse("curriculos:editar", args=[cv.pk]), {**CV, "puesto": "Gerente", "accion": "guardar"})
    assert f'id="{ID}"' in _vista_cv(cliente_empleado, cv.pk)                     # …y con cambios: hay que actualizarlo


def test_codigo_que_no_existe_lleva_marca(cliente_empleado):
    assert f'id="{ID}"' in _vista_cv(cliente_empleado, "ZZZZZZ")


def test_cv_con_plantilla_word_tambien(cliente_empleado, monkeypatch):
    from curriculos import views, word
    monkeypatch.setattr(views, "ruta_word", lambda clave: "x.docx")
    monkeypatch.setattr(word, "vista_png", lambda *a, **k: "<html><body><img src='data:,'></body></html>")
    assert f'id="{ID}"' in _vista_cv(cliente_empleado)


def _vista_carta(cliente, cod=""):
    return cliente.post(reverse("cartas:vista"), {**CARTA, "carta": cod}).content.decode()


def test_carta_sin_cobrar_lleva_marca_y_cobrada_no(cliente_empleado):
    assert f'id="{ID}"' in _vista_carta(cliente_empleado)
    cliente_empleado.post(reverse("cartas:nueva"), {**CARTA, "accion": "guardar"})
    c = ultima_carta()
    assert f'id="{ID}"' in _vista_carta(cliente_empleado, c.pk)
    cliente_empleado.post(reverse("cartas:cobrar", args=[c.pk]), CARTA)
    assert f'id="{ID}"' not in _vista_carta(cliente_empleado, c.pk)


def test_los_editores_mandan_el_codigo(cliente_empleado):
    cliente_empleado.post(reverse("cartas:nueva"), {**CARTA, "accion": "guardar"})
    c = ultima_carta()
    assert f'name="carta" value="{c.pk}"' in cliente_empleado.get(reverse("cartas:editar", args=[c.pk])).content.decode()


def test_el_pdf_cobrado_no_lleva_marca(cliente_empleado, monkeypatch):
    from curriculos import pdf
    vistos = []
    monkeypatch.setattr(pdf, "html_a_pdf", lambda html, destino: vistos.append(html) or (_ for _ in ()).throw(pdf.ErrorPDF("x")))
    cliente_empleado.post(reverse("curriculos:nuevo"), CV)
    cv = unico_cv()
    cliente_empleado.post(reverse("curriculos:cobrar", args=[cv.pk]), CV)
    cliente_empleado.post(reverse("curriculos:enviar", args=[cv.pk]), CV)
    assert vistos and all(ID not in h for h in vistos)
