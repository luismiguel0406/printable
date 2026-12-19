"""Importar los documentos de antes de Printable: se copian marcados, se registran y luego se reconocen."""
from datetime import timedelta
from decimal import Decimal

import fitz
import pytest
from django.urls import reverse
from django.utils import timezone

from cartas import almacen as almacen_cartas
from cartas.models import CobroCarta, ConfigCartas
from curriculos import almacen, sello
from curriculos.models import CobroCurriculum, ConfigCurriculos
from documentos import importar

pytestmark = pytest.mark.django_db

CV_ANA = ["Ana Pérez", "809-555-0101 · ana@correo.com", "Perfil", "Responsable.", "Experiencia laboral",
          "Cajera — Farmacia Carol (2019 – 2023)", "Educación", "Bachiller — Liceo Juan Pablo Duarte", "Referencias",
          "José Peña: 809-555-0190"]
CV_PEDRO = ["Pedro Gil", "849-555-0300", "Perfil", "Trabajador.", "Experiencia laboral", "Mensajero (2020 – 2023)",
            "Educación", "Bachiller", "Referencias", "Carmen Ruiz"]
CARTA = ["G SOTO INVENTORY", "CARTA DE TRABAJO", "A quien pueda interesar:",
         "Por medio de la presente hacemos constar que el señor Rafael Lantigua, portador de la cédula 223-0093740-0,",
         "labora en nuestra empresa desde enero de 2022.", "Atentamente,"]


def pdf(ruta, lineas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(); pg = doc.new_page(width=612, height=792)
    for i, l in enumerate(lineas):
        pg.insert_text((72, 72 + 18 * i), l, fontsize=10)
    doc.save(ruta)
    return ruta


@pytest.fixture
def vieja(tmp_path):
    base = tmp_path / "Mis documentos viejos"
    pdf(base / "CV Ana Perez.pdf", CV_ANA)
    pdf(base / "2021" / "pedro gil.pdf", CV_PEDRO)
    pdf(base / "carta rafael.pdf", CARTA)
    pdf(base / "factura luz.pdf", ["Factura 0001", "Total RD$ 500"])
    (base / "~$CV Ana Perez.docx").write_bytes(b"temporal de Word")
    (base / "notas.txt").write_text("hola")
    return base


@pytest.fixture(autouse=True)
def precios(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    ConfigCurriculos.objects.update_or_create(pk=1, defaults={"precio_hacer": Decimal("300"), "precio_actualizar": Decimal("150")})
    ConfigCartas.objects.update_or_create(pk=1, defaults={"precio": Decimal("200")})


def test_importa_copia_marcada_sin_tocar_los_originales(vieja):
    antes = {p: p.read_bytes() for p in vieja.rglob("*") if p.is_file()}
    resumen = importar.importar(vieja)
    assert (resumen["curriculos"], resumen["cartas"], resumen["saltados"]) == (2, 1, ["factura luz.pdf"])
    assert {p: p.read_bytes() for p in vieja.rglob("*") if p.is_file()} == antes   # la carpeta vieja no se toca
    cvs = {cv.cliente: cv for cv in almacen.todos()}
    assert set(cvs) == {"Ana Pérez", "Pedro Gil"}
    ana = cvs["Ana Pérez"]
    assert ana.importado and ana.origen.endswith("CV Ana Perez.pdf")
    assert (ana.telefono, ana.datos["telefono"], ana.datos["correo"]) == ("809-555-0101", "809-555-0101", "ana@correo.com")
    copia = ana.carpeta / "CV Ana Perez.pdf"
    assert copia.exists() and sello.leer_archivo(copia) == ana.pk
    [t] = almacen.transcripciones(ana.pk)
    assert t.tipo == "texto" and "Farmacia Carol" in t.texto and t.nombre == "Texto del documento importado"
    [carta] = almacen_cartas.todas()
    assert carta.importado and carta.tipo == "trabajo" and carta.persona == "Rafael Lantigua"
    assert sello.leer_archivo(carta.carpeta / "carta rafael.pdf") is None   # firma de cartas, no de currículums
    assert not CobroCurriculum.objects.exists() and not CobroCarta.objects.exists()


def test_importar_dos_veces_no_duplica(vieja):
    importar.importar(vieja)
    segundo = importar.importar(vieja)
    assert len(almacen.todos()) == 2 and segundo["repetidos"] == 3


def crear(ruta, nombre="memoria.pdf"):
    import shutil

    from django.conf import settings

    from trabajos.servicios import crear_trabajo_desde
    destino = settings.MEDIA_ROOT / "trabajos" / f"{timezone.now().timestamp()}-{ruta.name}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(ruta, destino)
    return crear_trabajo_desde(destino, nombre, "capturado")


def test_reimprimir_sin_cambios_solo_cobra_las_hojas(vieja, tmp_path):
    importar.importar(vieja)
    t = crear(vieja / "CV Ana Perez.pdf")
    assert t.curriculum_estado == "printable"
    c = crear(vieja / "carta rafael.pdf")
    assert c.carta_estado == "pagada"


def test_mismas_palabras_en_otro_orden_es_el_mismo_documento(vieja, tmp_path):
    importar.importar(vieja)
    desordenado = pdf(tmp_path / "ctrlp.pdf", CV_ANA[2:] + CV_ANA[:2])   # Ctrl+P puede sacar el texto en otro orden
    assert crear(desordenado).curriculum_estado == "printable"


def test_con_cambios_es_actualizar(vieja, tmp_path, cliente_empleado):
    importar.importar(vieja)
    nuevo = pdf(tmp_path / "ana 2026.pdf", CV_ANA + ["Curso de Excel — Infotep (2025)"])
    t = crear(nuevo)
    assert (t.curriculum_estado, t.curriculum_tipo, t.curriculum_reconocido) == ("pendiente", "actualizar", True)
    assert t.curriculum_codigo == next(cv.pk for cv in almacen.todos() if cv.cliente == "Ana Pérez")
    cliente_empleado.post(reverse("curriculos:decidir", args=[t.pk]), {"opcion": "cobrar"})
    assert CobroCurriculum.objects.get().total == Decimal("150")


def test_carta_importada_con_cambios_se_cobra(vieja, tmp_path):
    importar.importar(vieja)
    otra = pdf(tmp_path / "carta 2026.pdf", CARTA[:-1] + ["con un salario de RD$60,000.00.", "Atentamente,"])
    assert crear(otra).carta_estado == "pendiente"


def test_en_el_editor_un_importado_cobra_actualizar(vieja, cliente_empleado):
    importar.importar(vieja)
    ana = next(cv for cv in almacen.todos() if cv.cliente == "Ana Pérez")
    html = cliente_empleado.get(reverse("curriculos:editar", args=[ana.pk])).content.decode()
    assert "RD$ 150.00" in html and "Abrir el original" in html
    r = cliente_empleado.get(reverse("curriculos:original", args=[ana.pk]))
    assert r.status_code == 200 and "CV Ana Perez.pdf" in r["Content-Disposition"]
    lista = cliente_empleado.get(reverse("curriculos:lista")).content.decode()
    assert "Importado" in lista


def test_carta_importada_en_el_editor(vieja, cliente_empleado):
    importar.importar(vieja)
    [carta] = almacen_cartas.todas()
    html = cliente_empleado.get(reverse("cartas:editar", args=[carta.pk])).content.decode()
    assert "Abrir el original" in html
    assert cliente_empleado.get(reverse("cartas:original", args=[carta.pk])).status_code == 200
    assert "Importado" in cliente_empleado.get(reverse("cartas:lista")).content.decode()


def test_pantalla_importar_solo_el_dueno(client, cliente_empleado, vieja, settings):
    settings.IMPORTAR_EN_SEGUNDO_PLANO = False
    assert cliente_empleado.get(reverse("documentos_importar")).status_code == 403
    r = client.post(reverse("documentos_importar"), {"ruta": "no/existe"}, follow=True)
    assert "No encuentro esa carpeta" in r.content.decode()
    r = client.post(reverse("documentos_importar"), {"ruta": str(vieja)}, follow=True)
    html = r.content.decode()
    assert "2 currículums" in html and "1 carta" in html and "factura luz.pdf" in html
    assert "Importar documentos viejos" in client.get(reverse("documentos")).content.decode()


def test_un_archivo_danado_no_detiene_la_importacion(vieja):
    (vieja / "roto.pdf").write_bytes(b"%PDF-1.4 esto no es un pdf")
    resumen = importar.importar(vieja)
    assert resumen["curriculos"] == 2 and "roto.pdf" in resumen["errores"] + resumen["saltados"]


@pytest.mark.parametrize("lineas,nombre", [
    (["Marelyn ", "Nairoby", "Báez Serrano", "Fray Bartolomé de las casas 220", "849-889-6544"], "Marelyn Nairoby Báez Serrano"),
    (["A C E R C A D E M Í", "ELVIRA CANO", "PROFESION", "OBJETIVO"], "Elvira Cano"),
    (["CURRÍCULUM VITAE", "José Manuel Taveras", "Contador"], "José Manuel Taveras"),
    (["[Nombre]", "[Apellidos]", "Experiencia"], "Ana Perez"),
])
def test_nombre_del_cv(lineas, nombre, tmp_path):
    assert importar.nombre_de_cv("\n".join(lineas), tmp_path / "CV_Ana_Perez_2021.docx") == nombre


def test_importados_sin_cambios_no_cuentan_como_falta_cobrar(vieja, cliente_empleado):
    importar.importar(vieja)
    html = cliente_empleado.get(reverse("curriculos:lista")).content.decode()
    tabla = html[html.index("<table"):html.index("</table>")]
    assert "Falta cobrar" not in tabla and "Sin cobrar todavía" in tabla
    assert "Falta cobrar" not in cliente_empleado.get(reverse("documentos")).content.decode()
    assert "Falta cobrar" not in cliente_empleado.get(reverse("cartas:lista")).content.decode()


def test_carta_importada_toma_la_empresa_del_membrete(vieja):
    importar.importar(vieja)
    [carta] = almacen_cartas.todas()
    assert carta.empresa == "G Soto Inventory"
