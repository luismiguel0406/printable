"""Cuadre diario por correo (lo envía el vigilante) y gráfico del historial."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from cuadre import correo, secreto
from cuadre.models import ConfigCuadre

pytestmark = pytest.mark.django_db


def local(d, h=21, m=0):
    return timezone.make_aware(datetime.combine(d, time(h, m)))


@pytest.fixture
def cfg(settings, tmp_path):
    settings.DATOS_DIR = tmp_path
    c = ConfigCuadre.cargar()
    c.activo, c.hora, c.remitente, c.destinatarios = True, time(21, 0), "negocio@gmail.com", "dueno@hotmail.com"
    c.save()
    secreto.guardar_pendiente("abcd efgh ijkl mnop")
    secreto.absorber_pendiente(proteger=lambda carpeta: None)
    return ConfigCuadre.cargar()


class SmtpFalso:
    enviados = []

    def __init__(self, servidor, puerto, timeout=None):
        self.servidor = servidor

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, usuario, clave):
        self.usuario, self.clave = usuario, clave

    def send_message(self, msg):
        SmtpFalso.enviados.append((self.usuario, self.clave, msg))


@pytest.fixture(autouse=True)
def limpiar():
    SmtpFalso.enviados = []


def _venta(dia, monto):
    from papeleria.models import Venta
    v = Venta.objects.create(total=monto)
    Venta.objects.filter(pk=v.pk).update(fecha=local(dia, 15))


def test_la_clave_no_queda_en_la_base_de_datos(cfg, tmp_path):
    assert secreto.leer() == "abcdefghijklmnop" and cfg.clave_guardada
    assert not (tmp_path / secreto.PENDIENTE).exists()
    assert "abcd" not in str(ConfigCuadre.objects.values().first())


def test_contenido_del_cuadre(cfg):
    hoy = date(2026, 12, 12)
    _venta(hoy, Decimal("150"))
    _venta(hoy - timedelta(days=7), Decimal("100"))
    datos = correo.armar(hoy)
    assert datos["total"] == Decimal("150") and datos["categorias"]["Papelería"] == Decimal("150")
    assert datos["semana_pasada"] == Decimal("100") and datos["cambio"] == 50
    asunto, texto, html = correo.componer(datos)
    assert "Cuadre del sábado 12 de diciembre" in asunto and "RD$ 150.00" in texto and "<table" in html


DIA = date(2026, 12, 13)


def test_dia_sin_movimientos_sale_como_no_trabajado(cfg):
    _venta(DIA - timedelta(days=7), Decimal("100"))
    _venta(DIA - timedelta(days=1), Decimal("80"))  # el día de al lado no cuenta
    _venta(DIA + timedelta(days=1), Decimal("80"))
    datos = correo.armar(DIA)
    asunto, texto, html = correo.componer(datos)
    assert asunto == "Cuadre del domingo 13 de diciembre: no trabajado"
    for cuerpo in (texto, html):
        assert "No trabajado" in cuerpo and "RD$" not in cuerpo and "%)" not in cuerpo  # ni ceros ni «-100%»
        assert "alquiler" not in cuerpo


def test_dia_no_trabajado_conserva_el_aviso_del_respaldo(cfg, monkeypatch):
    monkeypatch.setattr("respaldo.tareas.alerta", lambda: "El respaldo lleva 4 días sin hacerse")
    _, texto, html = correo.componer(correo.armar(DIA))
    assert "No trabajado" in texto and "4 días sin hacerse" in texto and "4 días sin hacerse" in html


def _anulada():
    _venta(DIA, Decimal("50"))
    from papeleria.models import Venta
    Venta.objects.update(anulada=True)


def _fuera():
    from auditoria.models import ImpresionFuera
    ImpresionFuera.objects.create(id_registro=1, fecha=local(DIA, 11), impresora="EPSON", documento="tarea.pdf")


def _programa_fuera():
    from auditoria.models import ProgramaFuera
    ProgramaFuera.objects.create(fecha=local(DIA, 11), programa="Epson Scan 2")


def _trabajo_sin_imprimir():
    from trabajos.models import Trabajo
    t = Trabajo.objects.create(nombre_original="tarea.pdf")
    Trabajo.objects.filter(pk=t.pk).update(creado=local(DIA, 11))


def _alquiler_cancelado():
    from consolas.models import Alquiler, Consola
    Alquiler.objects.create(consola=Consola.objects.create(nombre="PS5 X", precio_hora=100, precio_media_hora=60), minutos=30, total=60, estado="cancelado",
                            inicio=local(DIA, 11), fin=local(DIA, 12))


def _carta_anulada():
    from cartas.models import CobroCarta
    c = CobroCarta.objects.create(carta_codigo="ABC123", total=200, huella="x", anulada=True)
    CobroCarta.objects.filter(pk=c.pk).update(fecha=local(DIA, 11))


@pytest.mark.parametrize("movimiento", [_anulada, _fuera, _programa_fuera, _trabajo_sin_imprimir, _alquiler_cancelado, _carta_anulada])
def test_un_dia_sin_cobros_pero_con_movimiento_si_se_trabajo(cfg, movimiento):
    """Si alguien usó la PC y no cobró nada, el dueño tiene que ver el RD$ 0.00, no «no trabajado»."""
    movimiento()
    asunto, texto, html = correo.componer(correo.armar(DIA))
    assert asunto.endswith("RD$ 0.00") and "No trabajado" not in texto + html


def test_las_cartas_anuladas_tambien_se_avisan(cfg):
    _carta_anulada()
    assert "1 venta(s) anulada(s)" in correo.componer(correo.armar(DIA))[1]


def test_envia_a_la_hora_una_sola_vez(cfg):
    hoy = date(2026, 12, 12)
    assert correo.tick(local(hoy, 20, 59), smtp=SmtpFalso) == []
    assert correo.tick(local(hoy, 21, 0), smtp=SmtpFalso) == [hoy]
    assert correo.tick(local(hoy, 21, 30), smtp=SmtpFalso) == []
    usuario, clave, msg = SmtpFalso.enviados[0]
    assert usuario == "negocio@gmail.com" and clave == "abcdefghijklmnop" and msg["To"] == "dueno@hotmail.com"


def test_si_la_pc_estaba_apagada_envia_el_dia_que_falto(cfg):
    hoy = date(2026, 12, 12)
    ConfigCuadre.objects.update(ultimo_dia=hoy - timedelta(days=2))
    assert correo.tick(local(hoy, 8, 0), smtp=SmtpFalso) == [hoy - timedelta(days=1)]
    assert "ayer" not in SmtpFalso.enviados[0][2]["Subject"].lower()


def test_no_acumula_mas_de_3_dias(cfg):
    hoy = date(2026, 12, 12)
    ConfigCuadre.objects.update(ultimo_dia=hoy - timedelta(days=30))
    assert correo.tick(local(hoy, 22, 0), smtp=SmtpFalso) == [hoy - timedelta(days=2), hoy - timedelta(days=1), hoy]


def test_error_de_envio_se_anota_y_se_reintenta(cfg):
    class Falla(SmtpFalso):
        def login(self, u, c):
            raise OSError("Username and Password not accepted")
    hoy = date(2026, 12, 12)
    assert correo.tick(local(hoy, 21, 0), smtp=Falla) == []
    c = ConfigCuadre.cargar()
    assert "Password" in c.ultimo_error and c.ultimo_dia is None
    assert correo.tick(local(hoy, 21, 1), smtp=SmtpFalso) == []  # espera antes de reintentar
    assert correo.tick(local(hoy, 21, 16), smtp=SmtpFalso) == [hoy]


def test_apagado_no_envia(cfg):
    ConfigCuadre.objects.update(activo=False)
    assert correo.tick(local(date(2026, 12, 12), 22), smtp=SmtpFalso) == []


def test_prueba_pedida_se_envia(cfg):
    ConfigCuadre.objects.update(prueba_pedida=True)
    correo.tick(local(date(2026, 12, 12), 10), smtp=SmtpFalso)
    c = ConfigCuadre.cargar()
    assert not c.prueba_pedida and c.prueba_resultado.startswith("Enviada") and "Prueba" in SmtpFalso.enviados[0][2]["Subject"]


def test_pantalla_solo_del_dueno_y_guarda_la_clave_aparte(client, cliente_empleado, settings, tmp_path):
    settings.DATOS_DIR = tmp_path
    url = reverse("cuadre:config")
    assert cliente_empleado.get(url).status_code in (302, 403)
    client.post(url, {"activo": "on", "hora": "21:00", "remitente": "negocio@gmail.com",
                      "destinatarios": "dueno@hotmail.com", "clave": "abcd efgh ijkl mnop"})
    c = ConfigCuadre.cargar()
    assert c.destinatarios == "dueno@hotmail.com" and (tmp_path / secreto.PENDIENTE).exists()
    client.post(url, {"accion": "prueba"})
    assert ConfigCuadre.cargar().prueba_pedida


def test_grafico_del_historial(client):
    _venta(timezone.localdate(), Decimal("80"))
    html = client.get(reverse("trabajos:por_dia"), {"rango": "30"}).content.decode()
    assert 'id="grafico-ventas"' in html and 'id="datos-grafico"' in html and "chart.umd" in html


def test_series_del_grafico_por_semana():
    from cuadre.grafico import series
    hoy = date(2026, 12, 12)
    _venta(hoy, Decimal("50"))
    _venta(hoy - timedelta(days=1), Decimal("25"))
    d = series(hoy, 365)
    assert d["agrupado"] == "semana" and sum(d["series"]["Papelería"]) == 75
    d30 = series(hoy, 30)
    assert d30["agrupado"] == "dia" and len(d30["etiquetas"]) == 30 and d30["series"]["Papelería"][-1] == 50
