from datetime import timedelta
from pathlib import Path

import pytest

from cartas import almacen as almacen_cartas  # noqa: F401
from curriculos import almacen as almacen_cv  # noqa: F401
from tests.almacenes import transcripciones, ultima_carta, unica_carta, unico_cv  # noqa: F401
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from curriculos import transcribir


from .test_curriculos import POST

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def audio(nombre="nota1.opus", datos=b"OggS\x00audio"):
    return SimpleUploadedFile(nombre, datos, "audio/ogg")


@pytest.fixture
def cv(cliente_empleado):
    cliente_empleado.post(reverse("curriculos:nuevo"), POST)
    return unico_cv()


def test_detectar_correo_telefono_y_fechas():
    t = ("Me llamo Ana, mi correo es Ana.Cruz@Gmail.com y mi número 809-555-0142, también (829) 555 0110 "
         "o +1 849 555 0000. Trabajé del 2018 al 2022 en la farmacia y estudié desde 2015.")
    d = transcribir.detectar(t)
    assert d["correos"] == ["ana.cruz@gmail.com"]
    assert d["telefonos"] == ["809-555-0142", "829-555-0110", "849-555-0000"]
    assert "2018 – 2022" in d["fechas"] and "2015" in d["fechas"]


def test_subir_varios_audios_los_transcribe_en_orden(cliente_empleado, cv):
    r = cliente_empleado.post(reverse("curriculos:audios", args=[cv.pk]),
                              {"audios": [audio("nota1.opus"), audio("nota2.ogg")]}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    ts = transcripciones(cv)
    assert [t.nombre for t in ts] == ["nota1.opus", "nota2.ogg"] and all(t.estado == "listo" for t in ts)
    html = r.content.decode()
    assert "nota1.opus" in html and "Texto de prueba de nota2.ogg" in html


def test_extension_no_permitida(cliente_empleado, cv):
    r = cliente_empleado.post(reverse("curriculos:audios", args=[cv.pk]), {"audios": [audio("virus.exe")]}, HTTP_HX_REQUEST="true")
    assert "virus.exe" in r.content.decode() and "no es un audio" in r.content.decode()
    assert not transcripciones(cv)


def test_texto_pegado_de_whatsapp(cliente_empleado, cv):
    r = cliente_empleado.post(reverse("curriculos:audios", args=[cv.pk]),
                              {"texto": "Hola, soy <b>Ana</b>, mi correo ana@x.com"}, HTTP_HX_REQUEST="true")
    [t] = transcripciones(cv)
    assert t.tipo == "texto" and t.estado == "listo" and t.nombre == "Texto pegado"
    html = r.content.decode()
    assert "&lt;b&gt;Ana&lt;/b&gt;" in html and 'data-valor="ana@x.com"' in html and 'data-campo="correo"' in html


def test_audio_en_curriculum_nuevo_lo_crea_y_redirige(cliente_empleado):
    r = cliente_empleado.post(reverse("curriculos:audios_nuevo"), {**POST, "audios": [audio()]}, HTTP_HX_REQUEST="true")
    cv = unico_cv()
    assert r["HX-Redirect"] == reverse("curriculos:editar", args=[cv.pk])
    assert cv.cliente == "María Fernanda Reyes" and len(transcripciones(cv)) == 1
    assert (cv.carpeta / "audios").is_dir() and len(list((cv.carpeta / "audios").iterdir())) == 1


def test_error_del_reconocedor_queda_marcado(cliente_empleado, cv, monkeypatch):
    def falla(ruta):
        raise transcribir.ErrorTranscripcion("El audio está dañado.")
    monkeypatch.setattr(transcribir, "transcriptor", lambda: falla)
    r = cliente_empleado.post(reverse("curriculos:audios", args=[cv.pk]), {"audios": [audio()]}, HTTP_HX_REQUEST="true")
    [t] = transcripciones(cv)
    assert t.estado == "error" and "dañado" in t.error and "dañado" in r.content.decode()


def _un_audio(cliente, cv):
    cliente.post(reverse("curriculos:audios", args=[cv.pk]), {"audios": [audio("nota.opus")]}, HTTP_HX_REQUEST="true")


def test_sin_clave_de_gemini_el_audio_queda_en_espera(settings, cliente_empleado, cv):
    settings.TRANSCRIPTOR_BACKEND = "gemini"
    _un_audio(cliente_empleado, cv)
    [t] = transcripciones(cv)
    assert t.estado == "pendiente" and "Falta configurar la IA" in t.error and t.reintentar
    html = cliente_empleado.get(reverse("curriculos:audios", args=[cv.pk])).content.decode()
    assert "En espera: Falta configurar la IA" in html


def test_sin_internet_se_reintenta_al_minuto_y_luego_sale(settings, cliente_empleado, cv, monkeypatch):
    from datetime import timedelta

    from django.utils import timezone

    from cuadre import secreto
    from ia import gemini
    from ia.models import ConfigIA
    settings.TRANSCRIPTOR_BACKEND = "gemini"
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": True, "modelo": "gemini-3.5-flash"})
    monkeypatch.setattr(secreto, "leer", lambda nombre="correo": "CLAVE" if nombre == "gemini" else None)
    respuestas = [gemini.ErrorIA("No hay conexión con Gemini.", True), "Me llamo Ana Pérez."]

    def falso(clave, modelo, audio_, mime, http=None):
        r = respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        assert (clave, modelo, mime) == ("CLAVE", "gemini-3.5-flash", "audio/ogg")
        return r
    monkeypatch.setattr(gemini, "transcribir", falso)
    _un_audio(cliente_empleado, cv)
    [t] = transcripciones(cv)
    assert t.estado == "pendiente" and "conexión" in t.error
    assert transcribir.procesar_pendientes() == 0          # todavía no pasó el minuto
    almacen_cv.actualizar_transcripcion(cv.pk, t.pk, reintentar=(timezone.now() - timedelta(seconds=1)).isoformat())
    assert transcribir.procesar_pendientes() == 1
    [t] = transcripciones(cv)
    assert (t.estado, t.texto, t.error) == ("listo", "Me llamo Ana Pérez.", "")


def test_audio_que_gemini_no_entiende_queda_en_error(settings, cliente_empleado, cv, monkeypatch):
    from cuadre import secreto
    from ia import gemini
    from ia.models import ConfigIA
    settings.TRANSCRIPTOR_BACKEND = "gemini"
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": True, "modelo": "m"})
    monkeypatch.setattr(secreto, "leer", lambda nombre="correo": "CLAVE")

    def falso(*a, **k):
        raise gemini.ErrorIA("Gemini no pudo procesarlo (Unsupported MIME type).", False)
    monkeypatch.setattr(gemini, "transcribir", falso)
    _un_audio(cliente_empleado, cv)
    [t] = transcripciones(cv)
    assert t.estado == "error" and "Unsupported" in t.error


def test_panel_se_refresca_mientras_hay_pendientes(cliente_empleado, cv, monkeypatch):
    monkeypatch.setattr(transcribir, "encolar", lambda: None)  # sigue «en cola» mientras se mira
    from curriculos.almacen import Transcripcion
    almacen_cv.cambiar_transcripciones(cv.pk, lambda lista: lista.extend([
        Transcripcion(pk=1, nombre="a.opus", orden=0, estado="pendiente"),
        Transcripcion(pk=2, nombre="b.opus", orden=1, estado="listo", texto="hola")]))
    html = cliente_empleado.get(reverse("curriculos:audios", args=[cv.pk])).content.decode()
    assert 'hx-trigger="every 2s"' in html and "Transcribiendo 2 de 2" in html
    almacen_cv.actualizar_transcripcion(cv.pk, 1, estado="listo")
    assert "every 2s" not in cliente_empleado.get(reverse("curriculos:audios", args=[cv.pk])).content.decode()


def test_quitar_transcripcion(cliente_empleado, cv):
    cliente_empleado.post(reverse("curriculos:audios", args=[cv.pk]), {"audios": [audio()]}, HTTP_HX_REQUEST="true")
    [t] = transcripciones(cv)
    ruta = t.ruta(cv.pk)
    assert ruta.exists() and ruta.parent.parent == cv.carpeta
    cliente_empleado.post(reverse("curriculos:audio_quitar", args=[cv.pk, t.pk]), HTTP_HX_REQUEST="true")
    assert not transcripciones(cv) and not ruta.exists()


def test_retencion_borra_audios_viejos_pero_guarda_el_texto(cliente_empleado, cv):
    from config.retencion import limpiar
    cliente_empleado.post(reverse("curriculos:audios", args=[cv.pk]), {"audios": [audio()]}, HTTP_HX_REQUEST="true")
    [t] = transcripciones(cv)
    ruta = t.ruta(cv.pk)
    almacen_cv.actualizar_transcripcion(cv.pk, t.pk, creado=(timezone.now() - timedelta(days=3)).isoformat())
    limpiar()
    [t] = transcripciones(cv)
    assert not ruta.exists() and not t.archivo and t.texto.startswith("Texto de prueba")


def test_editor_tiene_el_panel_de_audios(cliente_empleado, cv):
    html = cliente_empleado.get(reverse("curriculos:editar", args=[cv.pk])).content.decode()
    assert 'id="panel-audios"' in html and "Poner en el campo" in html
