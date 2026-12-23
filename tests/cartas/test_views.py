import io
from decimal import Decimal

import docx
import fitz
import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from cartas.models import CobroCarta, ConfigCartas, PlantillaCarta
from curriculos import sello
from trabajos.models import Trabajo

from .test_tipos import RAFAEL

pytestmark = pytest.mark.django_db
POST = {**RAFAEL, "tipo": "trabajo"}


@pytest.fixture(autouse=True)
def entorno(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    ConfigCartas.objects.update_or_create(pk=1, defaults={"precio": Decimal("200")})
    from curriculos import pdf as cvpdf

    def pdf_falso(html, destino):
        doc = fitz.open(); pg = doc.new_page(width=612, height=792)
        pg.insert_text((72, 72), "Carta de trabajo Rafael Rey Lantigua Jorge")
        destino.parent.mkdir(parents=True, exist_ok=True); doc.save(destino)
        return 1
    monkeypatch.setattr(cvpdf, "html_a_pdf", pdf_falso)


def crear(cliente, **cambios):
    cliente.post(reverse("cartas:nueva"), {**POST, "accion": "guardar", **cambios})
    return ultima_carta()


def test_lista_y_elegir_tipo(cliente_empleado):
    html = cliente_empleado.get(reverse("cartas:lista")).content.decode()
    assert "Todavía no hay cartas" in html
    html = cliente_empleado.get(reverse("cartas:nueva")).content.decode()
    for nombre in ("Carta de trabajo", "Carta de recomendación", "Carta de renuncia", "Carta de no objeción",
                   "Poder simple", "Solicitud de vacaciones"):
        assert nombre in html


def test_editor_del_tipo_muestra_sus_campos(cliente_empleado):
    html = cliente_empleado.get(reverse("cartas:nueva") + "?tipo=trabajo").content.decode()
    assert 'name="salario"' in html and 'name="desde"' in html and "RD$ 200.00" in html
    assert 'name="apoderado"' not in html


def test_guardar_crea_la_carta_y_recuerda_la_empresa(cliente_empleado):
    c = crear(cliente_empleado)
    assert (c.tipo, c.persona, c.empresa) == ("trabajo", "Rafael Rey Lantigua Jorge", "G Soto Inventory")
    assert c.datos["cedula"] == "223-0093740-0" and c.usuario == "caja"
    e = almacen_cartas.empresa("G Soto Inventory")
    assert (e["nombre"], e["firmante"]) == ("G Soto Inventory", "G. Soto")
    assert (almacen_cartas.CARTAS.base / "empresas.json").exists()
    r = cliente_empleado.get(reverse("cartas:empresa"), {"nombre": "g soto inventory"})
    assert r.json() == {"firmante": "G. Soto", "cargo_firmante": "", "ciudad": "Santo Domingo, República Dominicana",
                        "rnc": "", "telefono_empresa": ""}
    assert cliente_empleado.get(reverse("cartas:empresa"), {"nombre": "otra"}).json() == {}


def test_vista_previa(cliente_empleado):
    r = cliente_empleado.post(reverse("cartas:vista"), POST)
    assert "<b>Rafael Rey Lantigua Jorge</b>" in r.content.decode()


def test_no_imprime_ni_descarga_sin_cobrar(cliente_empleado):
    c = crear(cliente_empleado)
    for nombre in ("enviar", "word"):
        r = cliente_empleado.post(reverse(f"cartas:{nombre}", args=[c.pk]), POST, follow=True)
        assert "Cobra la carta antes" in r.content.decode()
    assert not Trabajo.objects.exists()


def test_faltan_datos(cliente_empleado):
    c = crear(cliente_empleado, cargo="")
    r = cliente_empleado.post(reverse("cartas:cobrar", args=[c.pk]), {**POST, "cargo": ""}, follow=True)
    assert "Falta: Cargo" in r.content.decode() and not CobroCarta.objects.exists()


def test_cobrar_y_enviar_a_imprimir(cliente_empleado):
    c = crear(cliente_empleado)
    r = cliente_empleado.post(reverse("cartas:cobrar", args=[c.pk]), POST, follow=True)
    assert "Carta cobrada: RD$ 200.00" in r.content.decode()
    r = cliente_empleado.post(reverse("cartas:enviar", args=[c.pk]), POST)
    t = Trabajo.objects.get()
    assert r["Location"].endswith(f"?trabajo={t.pk}") and t.nombre_original == "Carta de trabajo - Rafael Rey Lantigua Jorge.pdf"
    assert t.curriculum_estado == ""
    assert sello.leer_archivo(t.ruta_normalizada) is None  # no es la firma de currículums
    with fitz.open(t.ruta_normalizada) as d:
        assert sello.leer(d.metadata.get("keywords", ""), "carta") == c.pk
    cliente_empleado.post(reverse("cartas:enviar", args=[c.pk]), POST)        # reimprimir: no se vuelve a cobrar
    assert CobroCarta.objects.count() == 1 and Trabajo.objects.count() == 2


def test_descargar_word(cliente_empleado):
    c = crear(cliente_empleado)
    cliente_empleado.post(reverse("cartas:cobrar", args=[c.pk]), POST)
    r = cliente_empleado.post(reverse("cartas:word", args=[c.pk]), POST)
    assert "Carta de trabajo - Rafael Rey Lantigua Jorge.docx" in r["Content-Disposition"]
    d = docx.Document(io.BytesIO(b"".join(r.streaming_content)))
    assert sello.leer(d.core_properties.keywords, "carta") == c.pk
    assert any("Rafael Rey Lantigua Jorge" in p.text for p in d.paragraphs)


def test_solo_el_dueno(cliente_empleado, client):
    c = crear(cliente_empleado)
    cliente_empleado.post(reverse("cartas:cobrar", args=[c.pk]), POST)
    cobro = CobroCarta.objects.get()
    assert cliente_empleado.get(reverse("cartas:precio")).status_code == 403
    assert cliente_empleado.get(reverse("cartas:plantillas")).status_code == 403
    assert cliente_empleado.post(reverse("cartas:anular", args=[cobro.pk])).status_code == 403
    client.post(reverse("cartas:precio"), {"precio": "250"})
    assert ConfigCartas.cargar().precio == Decimal("250")
    client.post(reverse("cartas:anular", args=[cobro.pk]))
    cobro.refresh_from_db()
    assert cobro.anulada


def _docx(texto):
    d = docx.Document(); d.add_paragraph(texto)
    buf = io.BytesIO(); d.save(buf)
    return SimpleUploadedFile("mia.docx", buf.getvalue())


def test_plantilla_word_del_dueno(client, cliente_empleado):
    r = client.post(reverse("cartas:plantillas"), {"tipo": "trabajo", "nombre": "Mía", "archivo": _docx("{{ nada }}")})
    assert "«nada»" in r.content.decode() and not PlantillaCarta.objects.exists()
    client.post(reverse("cartas:plantillas"), {"tipo": "trabajo", "nombre": "Mía",
                                               "archivo": _docx("{{ el_senor }} {{ nombre }} gana {{ salario_letras }}")})
    p = PlantillaCarta.objects.get()
    html = cliente_empleado.get(reverse("cartas:nueva") + "?tipo=trabajo").content.decode()
    assert f'value="{p.clave}"' in html and "Mía" in html
    c = crear(cliente_empleado, plantilla=p.clave)
    assert c.plantilla == p.clave
    cliente_empleado.post(reverse("cartas:cobrar", args=[c.pk]), {**POST, "plantilla": p.clave})
    r = cliente_empleado.post(reverse("cartas:word", args=[c.pk]), {**POST, "plantilla": p.clave})
    d = docx.Document(io.BytesIO(b"".join(r.streaming_content)))
    assert d.paragraphs[0].text == "el señor Rafael Rey Lantigua Jorge gana cincuenta mil pesos dominicanos con 00/100"


def test_lista_busca_por_persona_o_empresa(cliente_empleado):
    crear(cliente_empleado)
    crear(cliente_empleado, nombre="Ana Pérez", empresa="Farmacia Carol", genero="F")
    html = cliente_empleado.get(reverse("cartas:lista"), {"q": "carol"}).content.decode()
    assert "Ana Pérez" in html and "Rafael" not in html


def test_la_fecha_vacia_queda_fija_al_guardar(cliente_empleado):
    from datetime import timedelta

    from django.utils import timezone
    c = crear(cliente_empleado, fecha="")
    assert c.datos["fecha"] == timezone.localdate().isoformat()
    cliente_empleado.post(reverse("cartas:cobrar", args=[c.pk]), {**POST, "fecha": ""})
    CobroCarta.objects.update(fecha=timezone.now() - timedelta(days=30))
    # otro día, con la fecha de hoy: es otra carta y se cobra
    r = cliente_empleado.post(reverse("cartas:enviar", args=[c.pk]), {**POST, "fecha": (timezone.localdate() + timedelta(days=1)).isoformat()}, follow=True)
    assert "Cobra la carta antes" in r.content.decode()


def test_el_word_descargado_no_queda_regado_en_temporales(cliente_empleado, settings, tmp_path):
    import tempfile
    from pathlib import Path
    antes = set(Path(tempfile.gettempdir()).iterdir())
    c = crear(cliente_empleado)
    cliente_empleado.post(reverse("cartas:cobrar", args=[c.pk]), POST)
    r = cliente_empleado.post(reverse("cartas:word", args=[c.pk]), POST)
    b"".join(r.streaming_content)
    assert set(Path(tempfile.gettempdir()).iterdir()) - antes == set()
    assert (c.carpeta / "Carta de trabajo - Rafael Rey Lantigua Jorge.docx").exists()


def test_la_empresa_recuerda_rnc_y_telefono(cliente_empleado):
    crear(cliente_empleado, rnc="131123456", telefono_empresa="8095551234")
    # otra carta de la misma empresa que no lleva esos campos no los borra
    crear(cliente_empleado, tipo="recomendacion")
    r = cliente_empleado.get(reverse("cartas:empresa"), {"nombre": "G Soto Inventory"}).json()
    assert (r["rnc"], r["telefono_empresa"]) == ("1-31-12345-6", "809-555-1234")


def test_editor_trae_rnc_y_telefono_opcionales(cliente_empleado):
    html = cliente_empleado.get(reverse("cartas:nueva") + "?tipo=trabajo").content.decode()
    assert 'name="rnc"' in html and 'name="telefono_empresa"' in html
    assert 'name="rnc"' not in cliente_empleado.get(reverse("cartas:nueva") + "?tipo=renuncia").content.decode()


def test_carta_cobrada_antes_de_estos_campos_sigue_pagada(cliente_empleado):
    from datetime import timedelta

    from django.utils import timezone

    from cartas import cobro
    c = crear(cliente_empleado)
    for campo in ("rnc", "telefono_empresa"):
        c.datos.pop(campo)                                              # como se guardó antes de esta versión
    c.save()
    CobroCarta.objects.create(carta_codigo=c.pk, tipo="trabajo", total=200, huella=cobro.huella(c))
    CobroCarta.objects.update(fecha=timezone.now() - timedelta(days=5))
    cliente_empleado.post(reverse("cartas:editar", args=[c.pk]), {**POST, "accion": "guardar"})
    c = almacen_cartas.obtener(c.pk)
    assert "rnc" in c.datos and cobro.estado(c).al_dia
    cliente_empleado.post(reverse("cartas:editar", args=[c.pk]), {**POST, "rnc": "131123456", "accion": "guardar"})
    assert not cobro.estado(almacen_cartas.obtener(c.pk)).al_dia       # ponerle el RNC sí es un cambio
