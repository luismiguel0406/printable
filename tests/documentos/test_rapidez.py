"""Con cientos de documentos en la carpeta, las pantallas no deben hacer una consulta por documento."""
import pytest
from django.urls import reverse

from cartas import almacen as almacen_cartas
from cartas.models import CobroCarta
from curriculos import almacen
from curriculos.models import CobroCurriculum
from documentos import carpeta

pytestmark = pytest.mark.django_db


@pytest.fixture
def muchos():
    for i in range(60):
        cv = almacen.crear(cliente=f"Cliente {i}", datos={"nombre": f"Cliente {i}"}, importado=i < 20)
        if i % 3 == 0:
            CobroCurriculum.objects.create(curriculum_codigo=cv.pk, tipo="hacer", total=300)
        c = almacen_cartas.crear(tipo="trabajo", persona=f"Persona {i}")
        if i % 2:
            CobroCarta.objects.create(carta_codigo=c.pk, total=200)


@pytest.mark.parametrize("nombre", ["curriculos:lista", "cartas:lista", "documentos"])
def test_listas_con_pocas_consultas(muchos, client, django_assert_max_num_queries, nombre):
    with django_assert_max_num_queries(25):
        assert client.get(reverse(nombre)).status_code == 200


def test_estados_en_lote_iguales_a_uno_por_uno(muchos):
    from cartas import cobro as cobro_cartas
    from curriculos import cobro
    cvs = almacen.todos()
    lote = cobro.estados(cvs)
    assert all(lote[cv.pk].al_dia == cobro.estado(cv).al_dia and lote[cv.pk].tipo == cobro.estado(cv).tipo for cv in cvs)
    cartas = almacen_cartas.todas()
    lote = cobro_cartas.estados(cartas)
    assert all(lote[c.pk].al_dia == cobro_cartas.estado(c).al_dia for c in cartas)


def test_buscar_una_carpeta_no_consulta_la_base_cada_vez(muchos, django_assert_max_num_queries):
    codigos = [cv.pk for cv in almacen.todos()]
    with django_assert_max_num_queries(0):
        for c in codigos:
            assert almacen.CURRICULOS.ruta(c) is not None


def test_el_indice_encuentra_carpetas_movidas_o_agregadas_a_mano(tmp_path):
    import shutil
    col = carpeta.Coleccion("Cartas")
    ruta = col.escribir("ABC234", "Ana", {"datos": {}})
    assert col.ruta("ABC234") == ruta
    nueva = ruta.with_name("Ana renombrada a mano (ABC234)")
    ruta.rename(nueva)
    assert col.ruta("ABC234") == nueva
    copia = ruta.parent / "Pegada desde otra PC (XYZ789)"
    shutil.copytree(nueva, copia)
    assert col.ruta("XYZ789") == copia
    shutil.rmtree(copia)
    assert col.ruta("XYZ789") is None


def test_la_lista_ve_los_cambios_hechos_fuera(tmp_path):
    import json
    col = carpeta.Coleccion("Cartas")
    ruta = col.escribir("ABC234", "Ana", {"datos": {"nombre": "Ana"}})
    assert col.listar() == [("ABC234", {"datos": {"nombre": "Ana"}})]
    (ruta / "datos.json").write_text(json.dumps({"datos": {"nombre": "Ana María"}}), "utf-8")
    assert col.listar()[0][1]["datos"]["nombre"] == "Ana María"


def test_cola_de_audios_vacia_sin_consultas(muchos, django_assert_max_num_queries):
    with django_assert_max_num_queries(0):
        assert almacen.audios_pendientes() == []


def test_cambiar_la_carpeta_se_nota_enseguida(tmp_path):
    from documentos.models import ConfigDocumentos
    carpeta.raiz()
    cfg = ConfigDocumentos.cargar()
    cfg.ruta = str(tmp_path / "otra")
    cfg.save()
    assert carpeta.raiz() == tmp_path / "otra"
