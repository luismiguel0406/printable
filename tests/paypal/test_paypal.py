import json
from datetime import datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from cuadre import secreto
from paypal import cliente, sincronizar
from paypal.models import ConfigPayPal, TransaccionPayPal

pytestmark = pytest.mark.django_db
RD = ZoneInfo("America/Santo_Domingo")


@pytest.fixture(autouse=True)
def datos(settings, tmp_path):
    settings.DATOS_DIR = tmp_path
    return tmp_path


def detalle(tid, valor, moneda="DOP", nombre="Garena Online", asunto="", evento="T0006", fecha="2026-12-14T15:20:00+0000"):
    return {"transaction_info": {"transaction_id": tid, "transaction_event_code": evento,
                                 "transaction_initiation_date": fecha, "transaction_status": "S",
                                 "transaction_amount": {"currency_code": moneda, "value": valor},
                                 "transaction_subject": asunto},
            "payer_info": {"payer_name": {"alternate_full_name": nombre}},
            "cart_info": {"item_details": [{"item_name": "Recarga"}]}}


class HttpFalso:
    """Responde token y páginas de transacciones; guarda cada pedido."""

    def __init__(self, paginas=None, token_status=200, buscar_status=200, error=None):
        self.paginas, self.token_status, self.buscar_status, self.error = paginas or [[]], token_status, buscar_status, error
        self.pedidos = []

    def __call__(self, metodo, url, headers, datos=None):
        self.pedidos.append((metodo, url, headers, datos))
        if self.error:
            raise self.error
        if url.endswith("/v1/oauth2/token"):
            return self.token_status, {"access_token": "tok"} if self.token_status == 200 else {"error": "invalid_client"}
        if self.buscar_status != 200:
            return self.buscar_status, {"name": "PERMISSION_DENIED"}
        pagina = int(parse_qs(urlparse(url).query)["page"][0])
        return 200, {"transaction_details": self.paginas[pagina - 1], "total_pages": len(self.paginas), "page": pagina}


# --- secreto por nombre ------------------------------------------------------
def test_secreto_por_nombre_no_se_mezcla(datos):
    secreto.guardar_pendiente("clave-gmail")
    secreto.guardar_pendiente("secreto-paypal", nombre="paypal")
    assert secreto.absorber_pendiente(proteger=lambda c: None, nombre="paypal", al_guardar=lambda ok: None)
    assert secreto.leer("paypal") == "secreto-paypal" and secreto.leer() is None
    secreto.absorber_pendiente(proteger=lambda c: None)
    assert secreto.leer() == "clave-gmail" and secreto.leer("paypal") == "secreto-paypal"


# --- cliente -----------------------------------------------------------------
def test_transacciones_recorre_todas_las_paginas():
    http = HttpFalso(paginas=[[detalle("A", "-100.00")], [detalle("B", "-50.00")]])
    desde, hasta = datetime(2026, 12, 8, tzinfo=RD), datetime(2026, 12, 15, tzinfo=RD)
    res = cliente.transacciones("id", "sec", desde, hasta, http=http)
    assert [d["transaction_info"]["transaction_id"] for d in res] == ["A", "B"]
    q = parse_qs(urlparse(http.pedidos[1][1]).query)
    assert q["start_date"] == ["2026-12-08T00:00:00-0400"] and q["fields"] == ["all"] and q["page_size"] == ["500"]
    assert http.pedidos[1][1].startswith("https://api-m.paypal.com/v1/reporting/transactions?")
    assert http.pedidos[1][2]["Authorization"] == "Bearer tok"


@pytest.mark.parametrize("http,texto", [
    (HttpFalso(token_status=401), "Client ID o Secret"),
    (HttpFalso(buscar_status=403), "Transaction Search"),
    (HttpFalso(error=OSError("sin red")), "conectar con PayPal"),
])
def test_errores_claros(http, texto):
    with pytest.raises(cliente.ErrorPayPal, match=texto):
        cliente.transacciones("id", "sec", datetime(2026, 12, 8, tzinfo=RD), datetime(2026, 12, 9, tzinfo=RD), http=http)


def test_rango_mayor_a_31_dias_se_parte():
    http = HttpFalso()
    cliente.transacciones("id", "sec", datetime(2026, 10, 1, tzinfo=RD), datetime(2026, 12, 1, tzinfo=RD), http=http)
    assert sum(1 for p in http.pedidos if "reporting" in p[1]) == 2


# --- normalizar y clasificar ---------------------------------------------------
def test_normalizar():
    n = sincronizar.normalizar(detalle("X1", "-9.99", "USD", nombre="Roblox Corporation"))
    assert n["id_paypal"] == "X1" and n["monto"] == Decimal("-9.99") and n["moneda"] == "USD"
    assert n["contraparte"] == "Roblox Corporation" and "Recarga" in n["descripcion"] and n["codigo"] == "T0006"
    assert n["fecha"] == datetime(2026, 12, 14, 15, 20, tzinfo=ZoneInfo("UTC"))


def test_textos_por_defecto_son_chips_pagostore_y_roblox():
    assert ConfigPayPal.cargar().lista_textos() == ["pagostore", "roblox"]


def test_clasificar_solo_cargos_salientes_sin_mayusculas():
    cfg = ConfigPayPal.cargar()
    cfg.textos = "garena,roblox"
    assert sincronizar.clasificar(sincronizar.normalizar(detalle("1", "-250", nombre="GARENA online")), cfg) == "garena"
    assert sincronizar.clasificar(sincronizar.normalizar(detalle("2", "-9.99", "USD", nombre="x", asunto="roblox robux")), cfg) == "roblox"
    assert sincronizar.clasificar(sincronizar.normalizar(detalle("3", "9.99", "USD", nombre="Roblox")), cfg) == ""
    assert sincronizar.clasificar(sincronizar.normalizar(detalle("4", "-500", nombre="Supermercado")), cfg) == ""


def test_guardar_no_duplica_y_respeta_lo_manual():
    cfg = ConfigPayPal.cargar()
    assert sincronizar.guardar([detalle("A", "-250"), detalle("B", "-80", nombre="Tienda")], cfg) == 2
    TransaccionPayPal.objects.filter(id_paypal="B").update(plataforma="roblox", plataforma_manual=True)
    assert sincronizar.guardar([detalle("A", "-250"), detalle("B", "-80", nombre="Tienda")], cfg) == 0
    assert TransaccionPayPal.objects.count() == 2
    assert TransaccionPayPal.objects.get(id_paypal="B").plataforma == "roblox"
    assert json.loads(TransaccionPayPal.objects.get(id_paypal="A").crudo)["transaction_info"]["transaction_id"] == "A"


# --- tarea del vigilante -------------------------------------------------------
def preparar(client_id="cid"):
    cfg = ConfigPayPal.cargar()
    cfg.client_id = client_id
    cfg.save()
    secreto.guardar_pendiente("sec", nombre="paypal")
    return cfg


def test_tick_absorbe_el_secret_y_hace_la_prueba():
    cfg = preparar()
    ConfigPayPal.objects.filter(pk=cfg.pk).update(prueba_pedida=True)
    http = HttpFalso(paginas=[[detalle("A", "-250"), detalle("B", "-9.99", "USD", nombre="Roblox")]])
    sincronizar.tick(ahora=datetime(2026, 12, 15, 11, 0, tzinfo=RD), http=http, proteger=lambda c: None)
    cfg.refresh_from_db()
    assert cfg.secret_guardado and not cfg.prueba_pedida and "Conexión correcta" in cfg.prueba_resultado
    assert "2 transacciones" in cfg.prueba_resultado and TransaccionPayPal.objects.count() == 2
    q = parse_qs(urlparse(http.pedidos[1][1]).query)
    assert q["start_date"] == ["2026-12-08T11:00:00-0400"]


def test_tick_prueba_con_error_lo_cuenta():
    cfg = preparar()
    ConfigPayPal.objects.filter(pk=cfg.pk).update(prueba_pedida=True)
    sincronizar.tick(ahora=datetime(2026, 12, 15, 11, 0, tzinfo=RD), http=HttpFalso(token_status=401), proteger=lambda c: None)
    cfg.refresh_from_db()
    assert "Client ID o Secret" in cfg.prueba_resultado and not cfg.prueba_pedida


def test_tick_diario_desde_las_6_una_vez_al_dia():
    preparar()
    http = HttpFalso(paginas=[[detalle("A", "-250")]])
    sincronizar.tick(ahora=datetime(2026, 12, 15, 5, 30, tzinfo=RD), http=http, proteger=lambda c: None)
    assert not [p for p in http.pedidos if "reporting" in p[1]]
    sincronizar.tick(ahora=datetime(2026, 12, 15, 6, 5, tzinfo=RD), http=http, proteger=lambda c: None)
    sincronizar.tick(ahora=datetime(2026, 12, 15, 9, 0, tzinfo=RD), http=http, proteger=lambda c: None)
    busquedas = [p for p in http.pedidos if "reporting" in p[1]]
    assert len(busquedas) == 1 and parse_qs(urlparse(busquedas[0][1]).query)["start_date"] == ["2026-12-12T00:00:00-0400"]


def test_tick_sin_configurar_no_llama_a_paypal():
    http = HttpFalso()
    sincronizar.tick(ahora=datetime(2026, 12, 15, 7, 0, tzinfo=RD), http=http, proteger=lambda c: None)
    assert http.pedidos == []


# --- pantalla ------------------------------------------------------------------
def test_empleado_no_entra(cliente_empleado):
    assert cliente_empleado.get(reverse("paypal:config")).status_code == 403


def test_guardar_deja_el_secret_pendiente_y_nunca_en_pantalla(client, datos):
    r = client.post(reverse("paypal:config"), {"client_id": "AbC123", "secret": "  EL-SECRETO-XYZ ", "textos": "Garena,Roblox"})
    assert r.status_code == 302
    assert (datos / "paypal_pendiente.txt").read_text() == "EL-SECRETO-XYZ"
    cfg = ConfigPayPal.cargar()
    assert cfg.client_id == "AbC123" and "EL-SECRETO" not in json.dumps(list(ConfigPayPal.objects.values()), default=str)
    html = client.get(reverse("paypal:config")).content.decode()
    assert "EL-SECRETO" not in html and 'type="password"' in html


def test_guardar_sin_secret_no_borra_el_anterior(client, datos):
    client.post(reverse("paypal:config"), {"client_id": "AbC", "secret": "", "textos": "pagostore,roblox"})
    assert not (datos / "paypal_pendiente.txt").exists()


def test_probar_conexion_queda_pedida(client):
    client.post(reverse("paypal:config"), {"accion": "prueba"})
    assert ConfigPayPal.cargar().prueba_pedida


def test_lista_muestra_cargos_y_permite_asignar(client):
    cfg = ConfigPayPal.cargar()
    cfg.textos = "garena,roblox"
    cfg.save()
    sincronizar.guardar([detalle("A", "-250.00"), detalle("B", "-9.99", "USD", nombre="Tienda <b>X</b>")], cfg)
    html = client.get(reverse("paypal:config")).content.decode()
    assert "-250.00 DOP" in html and "-9.99 USD" in html and "Tienda &lt;b&gt;X&lt;/b&gt;" in html
    assert '<option value="garena" selected>garena</option>' in html
    b = TransaccionPayPal.objects.get(id_paypal="B")
    client.post(reverse("paypal:asignar", args=[b.pk]), {"plataforma": "roblox"})
    b.refresh_from_db()
    assert b.plataforma == "roblox" and b.plataforma_manual


def test_tick_diario_con_error_reintenta_en_una_hora():
    cfg = preparar()
    malo = HttpFalso(token_status=401)
    sincronizar.tick(ahora=datetime(2026, 12, 15, 6, 5, tzinfo=RD), http=malo, proteger=lambda c: None)
    sincronizar.tick(ahora=datetime(2026, 12, 15, 6, 30, tzinfo=RD), http=malo, proteger=lambda c: None)
    assert len(malo.pedidos) == 1
    cfg.refresh_from_db()
    assert "Client ID o Secret" in cfg.ultimo_error
    bueno = HttpFalso(paginas=[[detalle("A", "-250")]])
    sincronizar.tick(ahora=datetime(2026, 12, 15, 7, 10, tzinfo=RD), http=bueno, proteger=lambda c: None)
    cfg.refresh_from_db()
    assert cfg.ultimo_error == "" and TransaccionPayPal.objects.count() == 1


def test_un_solo_campo_de_chips_se_normaliza(client):
    client.post(reverse("paypal:config"), {"client_id": "A", "secret": "", "textos": " PagoStore , roblox,, ROBLOX ,Garena"})
    assert ConfigPayPal.cargar().textos == "pagostore,roblox,garena"
    html = client.get(reverse("paypal:config")).content.decode()
    assert html.count('name="textos"') == 1 and 'class="chips"' in html


def test_chips_vacios_no_se_aceptan(client):
    r = client.post(reverse("paypal:config"), {"client_id": "A", "secret": "", "textos": " , "})
    assert r.status_code == 200 and "al menos un nombre" in r.content.decode()


def test_asignar_solo_acepta_chips(client):
    cfg = ConfigPayPal.cargar()
    sincronizar.guardar([detalle("A", "-250.00")], cfg)
    t = TransaccionPayPal.objects.get()
    client.post(reverse("paypal:asignar", args=[t.pk]), {"plataforma": "inventado"})
    t.refresh_from_db()
    assert t.plataforma == "" and not t.plataforma_manual
