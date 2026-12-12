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
                      "destinatarios": "luismigueldelorbe@hotmail.com", "clave": "abcd efgh ijkl mnop"})
    c = ConfigCuadre.cargar()
    assert c.destinatarios == "luismigueldelorbe@hotmail.com" and (tmp_path / secreto.PENDIENTE).exists()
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
