"""En Imprimir: un CV con certificados anexados o escaneado también se reconoce (y se cobra el servicio una vez)."""
from decimal import Decimal

import pytest
from django.urls import reverse

from curriculos import detector
from curriculos.models import CobroCurriculum, ConfigCurriculos
from documentos import importar, ocr
from tests.documentos.test_importar_anexos import CERTIFICADO, imagen, varias
from tests.documentos.test_importar import CV_ANA

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def entorno(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.OCR_BACKEND = "falso"
    ocr.FALSO.clear()
    ConfigCurriculos.objects.update_or_create(pk=1, defaults={"precio_hacer": Decimal("300"), "precio_actualizar": Decimal("150")})


def crear(ruta):
    from trabajos.servicios import crear_trabajo_desde
    return crear_trabajo_desde(ruta, ruta.name, "capturado")


def test_cv_con_certificados_delante(tmp_path):
    ruta = varias(tmp_path / "in" / "ana.pdf", [CERTIFICADO, CERTIFICADO, CV_ANA, CERTIFICADO])
    assert detector.revisar(ruta) == "cv"
    t = crear(ruta)
    assert (t.curriculum_estado, t.curriculum_tipo) == ("pendiente", "hacer")


def test_cv_escaneado(tmp_path):
    ruta = imagen(tmp_path / "in" / "escaneado.pdf", CV_ANA)
    t = crear(ruta)
    assert t.curriculum_estado == "pendiente"


def test_escaneado_que_no_es_cv_no_pregunta(tmp_path):
    ruta = imagen(tmp_path / "in" / "acta.pdf", ["Acta de nacimiento", "Oficialía del Estado Civil", "Libro 12 Folio 30"])
    assert crear(ruta).curriculum_estado == ""


def test_escaneado_cobrado_no_se_vuelve_a_cobrar(tmp_path, cliente_empleado):
    ruta = imagen(tmp_path / "in" / "escaneado.pdf", CV_ANA)
    t = crear(ruta)
    cliente_empleado.post(reverse("curriculos:decidir", args=[t.pk]), {"opcion": "cobrar"})
    assert CobroCurriculum.objects.count() == 1
    otra = imagen(tmp_path / "in2" / "otra vez.pdf", CV_ANA)
    assert crear(otra).curriculum_estado == "printable"     # ya pagado: solo las hojas


def test_importado_escaneado_sin_cambios_solo_cobra_hojas(tmp_path):
    vieja = tmp_path / "viejos"
    imagen(vieja / "cv escaneado.pdf", CV_ANA)
    importar.importar(vieja)
    t = crear(imagen(tmp_path / "in" / "cv escaneado.pdf", CV_ANA))
    assert t.curriculum_estado == "printable"


def test_importado_con_anexos_sin_cambios_solo_cobra_hojas(tmp_path):
    vieja = tmp_path / "viejos"
    varias(vieja / "ana.pdf", [CERTIFICADO, CV_ANA])
    importar.importar(vieja)
    t = crear(varias(tmp_path / "in" / "ana.pdf", [CERTIFICADO, CV_ANA]))
    assert t.curriculum_estado == "printable"


def test_no_lee_dos_veces_la_misma_hoja(tmp_path, monkeypatch):
    ruta = imagen(tmp_path / "in" / "escaneado.pdf", CV_ANA)
    leidas = []
    real = ocr._falso
    monkeypatch.setattr(ocr, "_falso", lambda p: leidas.append(1) or real(p))
    crear(ruta)
    assert len(leidas) == 1
