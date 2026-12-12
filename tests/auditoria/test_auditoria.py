from datetime import timedelta

import pytest
from django.utils import timezone

from auditoria import servicios
from auditoria.eventos import EventoImpresion, parsear
from auditoria.models import ImpresionFuera, PeriodoSinVigilancia
from impresora.models import Impresora

pytestmark = pytest.mark.django_db


def evento(id_registro=1, documento="Factura.docx", impresora="EPSON L355 Series", paginas=2):
    return EventoImpresion(id_registro, timezone.now(), documento, "Caja", impresora, paginas)


def test_primer_latido_no_crea_periodo():
    assert servicios.latir(timezone.now()) is None
    assert PeriodoSinVigilancia.objects.count() == 0


def test_hueco_mayor_a_2_min_crea_periodo():
    t0 = timezone.now()
    servicios.latir(t0)
    p = servicios.latir(t0 + timedelta(minutes=10))
    assert p is not None and p.inicio == t0 and p.fin == t0 + timedelta(minutes=10)


def test_hueco_corto_no_crea_periodo():
    t0 = timezone.now()
    servicios.latir(t0)
    assert servicios.latir(t0 + timedelta(seconds=90)) is None


def test_registrar_ignora_trabajos_del_sistema():
    from trabajos.models import Trabajo

    t = Trabajo.objects.create(nombre_original="foto.jpg", id_cola=12, impresora_cola="EPSON L355 Series",
                               enviado_en=timezone.now())
    e = EventoImpresion(1, timezone.now(), f"Printable#{t.pk} foto.jpg", "Caja", "EPSON L355 Series", 1, id_cola=12)
    assert servicios.registrar_eventos([e]) == []


def test_nombre_printable_sin_trabajo_real_se_registra():
    assert len(servicios.registrar_eventos([evento(documento="Printable#5 foto.jpg")])) == 1


def test_registrar_ignora_impresoras_virtuales():
    Impresora.objects.create(nombre_windows="Mi PDF", virtual=True)
    eventos = [evento(1, impresora="Printable"), evento(2, impresora="Microsoft Print to PDF"), evento(3, impresora="Mi PDF")]
    assert servicios.registrar_eventos(eventos) == []


def test_registrar_no_duplica():
    servicios.registrar_eventos([evento(7)])
    servicios.registrar_eventos([evento(7)])
    assert ImpresionFuera.objects.count() == 1
    f = ImpresionFuera.objects.get()
    assert (f.documento, f.usuario, f.impresora, f.paginas) == ("Factura.docx", "Caja", "EPSON L355 Series", 2)


def test_pendientes_cuenta_no_revisados():
    servicios.registrar_eventos([evento(1), evento(2)])
    t0 = timezone.now()
    servicios.latir(t0)
    servicios.latir(t0 + timedelta(minutes=5))
    ImpresionFuera.objects.filter(id_registro=1).update(revisado=True)
    assert servicios.pendientes() == 1  # los periodos sin vigilancia solo se informan en Historial


XML = """<Eventos><Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System>
<Provider Name="Microsoft-Windows-PrintService"/><EventID>307</EventID>
<TimeCreated SystemTime="2026-11-27T22:15:03.1234567Z"/><EventRecordID>812</EventRecordID></System>
<UserData><DocumentPrinted xmlns="http://manifests.microsoft.com/win/2005/08/windows/printing/spooler/core/events">
<Param1>12</Param1><Param2>Factura.docx</Param2><Param3>Caja</Param3><Param4>\\\\PC</Param4>
<Param5>EPSON L355 Series</Param5><Param6>USB001</Param6><Param7>12345</Param7><Param8>3</Param8>
</DocumentPrinted></UserData></Event></Eventos>"""


def test_parsear_evento_307():
    [e] = parsear(XML)
    assert (e.id_registro, e.documento, e.usuario, e.impresora, e.paginas) == (812, "Factura.docx", "Caja", "EPSON L355 Series", 3)
    assert e.id_cola == 12
    assert timezone.is_aware(e.fecha) and e.fecha.year == 2026 and e.fecha.hour == 22


def test_parsear_vacio():
    assert parsear("<Eventos></Eventos>") == []


def test_pc_apagada_no_cuenta_como_hueco():
    t0 = timezone.now()
    servicios.latir(t0)
    # La PC se apagó de noche y arrancó 8 h después; el vigilante late 40 s tras arrancar.
    arranque = t0 + timedelta(hours=8)
    assert servicios.latir(arranque + timedelta(seconds=40), arranque=arranque) is None


def test_vigilante_detenido_con_pc_encendida_si_cuenta():
    t0 = timezone.now()
    servicios.latir(t0)
    arranque = t0 - timedelta(days=1)  # la PC lleva encendida desde ayer
    p = servicios.latir(t0 + timedelta(minutes=20), arranque=arranque)
    assert p is not None and p.inicio == t0


# --- Windows oculta el nombre del documento en el registro («Print Document») ---------------------
def _trabajo_enviado(hace_min=1, id_cola=41, impresora="EPSON L355 Series"):
    from trabajos.models import Trabajo

    return Trabajo.objects.create(nombre_original="factura.pdf", enviado_en=timezone.now() - timedelta(minutes=hace_min),
                                  id_cola=id_cola, impresora_cola=impresora)


def test_nombre_oculto_pero_mismo_numero_e_impresora_es_de_printable():
    _trabajo_enviado()
    e = EventoImpresion(1, timezone.now(), "Print Document", "Caja", "EPSON L355 Series", 2, id_cola=41)
    assert servicios.registrar_eventos([e]) == []


def test_nombre_oculto_con_otro_numero_es_de_afuera():
    _trabajo_enviado()
    e = EventoImpresion(2, timezone.now(), "Print Document", "Caja", "EPSON L355 Series", 2, id_cola=42)
    assert len(servicios.registrar_eventos([e])) == 1


def test_mismo_numero_pero_trabajo_viejo_es_de_afuera():
    """Windows reinicia la numeración al reiniciar la cola: un número viejo no autoriza."""
    _trabajo_enviado(hace_min=180)
    e = EventoImpresion(3, timezone.now(), "Print Document", "Caja", "EPSON L355 Series", 2, id_cola=41)
    assert len(servicios.registrar_eventos([e])) == 1


def test_mismo_numero_en_otra_impresora_es_de_afuera():
    _trabajo_enviado()
    e = EventoImpresion(4, timezone.now(), "Print Document", "Caja", "HP DeskJet 2700", 2, id_cola=41)
    assert len(servicios.registrar_eventos([e])) == 1


def test_nombre_visible_de_otro_trabajo_con_mismo_numero_es_de_afuera():
    t = _trabajo_enviado()
    e = EventoImpresion(5, timezone.now(), f"Printable#{t.pk + 99} otro.pdf", "Caja", "EPSON L355 Series", 2, id_cola=41)
    assert len(servicios.registrar_eventos([e])) == 1
