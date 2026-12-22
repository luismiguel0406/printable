"""Respaldo diario: base de datos + documentos en un USB o carpeta de la nube, y volver a ponerlo."""
import json
import os
import sqlite3
import zipfile
from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from curriculos import almacen
from curriculos import datos as D
from respaldo import copiar, tareas
from respaldo.models import ConfigRespaldo

pytestmark = pytest.mark.django_db


@pytest.fixture
def sitio(settings, tmp_path):
    settings.DATOS_DIR = tmp_path / "datos"
    settings.MEDIA_ROOT = tmp_path / "datos" / "media"
    settings.MEDIA_ROOT.mkdir(parents=True)
    (settings.DATOS_DIR / ".clave_secreta").write_text("la-clave")
    usb = tmp_path / "usb"
    usb.mkdir()
    return tmp_path


@pytest.fixture
def cfg(sitio):
    return copiar.configurar(sitio / "usb")


def hoy(h=21, dias=0):
    return timezone.make_aware(datetime(2026, 12, 21, h, 0)) + timedelta(days=dias)


def un_cv(nombre="Ana Pérez"):
    return almacen.crear(cliente=nombre, datos={**D.vacio(), "nombre": nombre})


def zips(cfg):
    return sorted((copiar.localizar(cfg) / "Datos").glob("*.zip"))


# --- destino ---------------------------------------------------------------------------------------------------
def test_configurar_crea_la_carpeta_con_su_marca(sitio):
    cfg = copiar.configurar(sitio / "usb")
    d = sitio / "usb" / copiar.NOMBRE
    assert cfg.ruta == str(d) and json.loads((d / copiar.MARCA).read_text())["id"] == cfg.marca
    assert copiar.localizar(cfg) == d


def test_nunca_escribe_en_el_usb_de_un_cliente(sitio, cfg):
    """Mismo lugar (E:), otra memoria: sin la marca no se copia nada."""
    import shutil
    shutil.rmtree(sitio / "usb")
    (sitio / "usb").mkdir()
    with pytest.raises(copiar.ErrorRespaldo, match="No encuentro"):
        copiar.respaldar(hoy())
    assert list((sitio / "usb").iterdir()) == []
    d = sitio / "usb" / copiar.NOMBRE
    d.mkdir()
    (d / copiar.MARCA).write_text('{"id": "de-otro-negocio"}')
    with pytest.raises(copiar.ErrorRespaldo):
        copiar.respaldar(hoy())
    assert not (d / "Datos").exists()


def test_encuentra_el_usb_aunque_cambie_de_letra(sitio, cfg, monkeypatch):
    d = copiar.localizar(cfg)
    nueva = sitio / "F" / d.relative_to(d.anchor)
    nueva.parent.mkdir(parents=True)
    d.rename(nueva)
    monkeypatch.setattr(copiar, "unidades", lambda: [sitio / "F"])
    assert copiar.localizar(cfg) == nueva


def test_reconoce_un_respaldo_de_antes_en_una_pc_nueva(sitio, cfg):
    vieja = cfg.marca
    ConfigRespaldo.objects.all().delete()
    assert copiar.configurar(sitio / "usb").marca == vieja
    assert copiar.configurar(sitio / "usb" / copiar.NOMBRE).ruta == cfg.ruta      # también si escoge la de adentro


@pytest.mark.parametrize("cual", ["datos", "Documentos", "datos/media"])
def test_no_deja_respaldar_dentro_de_los_mismos_datos(sitio, cual):
    (sitio / cual).mkdir(exist_ok=True, parents=True)
    with pytest.raises(copiar.ErrorRespaldo, match="misma carpeta"):
        copiar.configurar(sitio / cual)


def test_carpeta_que_no_existe_o_incompleta(sitio):
    with pytest.raises(copiar.ErrorRespaldo, match="No encuentro"):
        copiar.configurar(sitio / "nada")
    with pytest.raises(copiar.ErrorRespaldo, match="completa"):
        copiar.configurar("respaldo")


# --- copia -----------------------------------------------------------------------------------------------------
def test_copia_base_plantillas_clave_y_documentos(sitio, cfg, settings, admin_user):
    cv = un_cv()
    p = settings.MEDIA_ROOT / "curriculos" / "plantillas" / "mia.docx"
    p.parent.mkdir(parents=True); p.write_bytes(b"docx")
    t = settings.MEDIA_ROOT / "trabajos" / "cedula.pdf"
    t.parent.mkdir(parents=True); t.write_bytes(b"cliente")
    r = copiar.respaldar(hoy())
    [z] = zips(cfg)
    with zipfile.ZipFile(z) as f:
        nombres = f.namelist()
        assert {"db.sqlite3", ".clave_secreta", "info.json", "media/curriculos/plantillas/mia.docx"} <= set(nombres)
        assert not any("trabajos" in n for n in nombres)            # lo que mandan a imprimir los clientes no se guarda
        f.extract("db.sqlite3", sitio / "x")
    con = sqlite3.connect(sitio / "x" / "db.sqlite3")
    assert con.execute("select count(*) from auth_user").fetchone()[0] >= 1
    con.close()
    copia = copiar.localizar(cfg) / "Documentos" / "Currículums" / f"Ana Pérez ({cv.pk})" / "datos.json"
    assert json.loads(copia.read_text("utf-8"))["cliente"] == "Ana Pérez"
    assert r["copiados"] >= 1
    c = ConfigRespaldo.cargar()
    assert c.ultimo_ok == hoy() and c.ultimo_error == ""


def test_segunda_vez_solo_copia_lo_que_cambio(sitio, cfg):
    un_cv(); un_cv("Luis")
    copiar.respaldar(hoy())
    assert copiar.respaldar(hoy(22))["copiados"] == 0
    un_cv("Nueva")
    assert copiar.respaldar(hoy(23))["copiados"] == 1


def test_no_copia_audios_ni_temporales(sitio, cfg):
    cv = un_cv()
    (cv.carpeta / "audios").mkdir(); (cv.carpeta / "audios" / "nota.opus").write_bytes(b"a")
    (cv.carpeta / "~$cv.docx").write_bytes(b"x"); (cv.carpeta / ".tmp-1.json").write_bytes(b"x")
    copiar.respaldar(hoy())
    d = copiar.localizar(cfg) / "Documentos"
    assert sorted(p.name for p in d.rglob("*") if p.is_file()) == ["datos.json"]


def test_lo_borrado_o_cambiado_queda_en_anteriores_60_dias(sitio, cfg):
    cv = un_cv()
    copiar.respaldar(hoy())
    original = (cv.carpeta / "datos.json").read_text("utf-8")
    (cv.carpeta / "datos.json").write_text('{"dañado": 1}' * 3, "utf-8")
    copiar.respaldar(hoy(dias=1))
    d = copiar.localizar(cfg)
    [vieja] = list((d / "Anteriores" / "2026-12-22").rglob("datos.json"))
    assert vieja.read_text("utf-8") == original
    copiar.respaldar(hoy(dias=62))
    assert not (d / "Anteriores" / "2026-12-22").exists()


def test_si_desaparece_la_carpeta_de_documentos_no_borra_la_copia(sitio, cfg, settings):
    import shutil
    un_cv()
    copiar.respaldar(hoy())
    shutil.rmtree(settings.CARPETA_DOCUMENTOS)
    with pytest.raises(copiar.ErrorRespaldo, match="documentos"):
        copiar.respaldar(hoy(dias=1))
    assert list((copiar.localizar(cfg) / "Documentos").rglob("datos.json"))


def test_un_archivo_ocupado_no_detiene_el_respaldo(sitio, cfg, monkeypatch):
    un_cv(); malo = un_cv("Bloqueado")
    real = copiar.shutil.copy2

    def copia(o, d, **k):
        if malo.pk in str(o):
            raise PermissionError("en uso")
        return real(o, d, **k)
    monkeypatch.setattr(copiar.shutil, "copy2", copia)
    r = copiar.respaldar(hoy())
    assert r["copiados"] == 1 and len(r["ocupados"]) == 1


def test_disco_lleno_se_explica(sitio, cfg, monkeypatch):
    import errno
    un_cv()
    monkeypatch.setattr(copiar.shutil, "copy2", lambda *a, **k: (_ for _ in ()).throw(OSError(errno.ENOSPC, "lleno")))
    with pytest.raises(copiar.ErrorRespaldo, match="espacio"):
        copiar.respaldar(hoy())


def test_cuales_se_quedan():
    n = [f"Printable {d:%Y-%m-%d %H%M}.zip" for d in
         [datetime(2026, 12, 21, 20) - timedelta(days=i) for i in range(400)]]
    n.append("Printable 2026-12-10 0900.zip")                       # dos el mismo día: queda la última
    quedan = copiar.a_conservar(n)
    assert n[0] in quedan and n[13] in quedan and n[14] not in quedan
    assert "Printable 2026-12-10 0900.zip" not in quedan
    assert "Printable 2026-10-31 2000.zip" in quedan and "Printable 2026-10-30 2000.zip" not in quedan
    assert len([x for x in quedan if x.startswith("Printable 2025")]) == 0 and len(quedan) == 14 + 11


# --- cuándo ----------------------------------------------------------------------------------------------------
def test_toca_a_la_hora_y_una_vez(sitio, cfg):
    assert not tareas.toca(ConfigRespaldo(), hoy())                 # sin configurar
    assert tareas.toca(cfg, hoy(21))
    copiar.respaldar(hoy(21))
    c = ConfigRespaldo.cargar()
    assert not tareas.toca(c, hoy(22)) and not tareas.toca(c, hoy(9, 1)) and tareas.toca(c, hoy(21, 1))
    assert tareas.toca(c, hoy(9, 2))                                 # la PC estuvo apagada anoche


def test_si_falla_espera_diez_minutos(sitio, cfg):
    import shutil
    shutil.rmtree(sitio / "usb")
    tareas.tick(hoy(21))
    c = ConfigRespaldo.cargar()
    assert "No encuentro" in c.ultimo_error
    assert not tareas.toca(c, hoy(21) + timedelta(minutes=5)) and tareas.toca(c, hoy(21) + timedelta(minutes=11))


def test_alerta_para_el_cuadre(sitio):
    assert tareas.alerta(hoy()) == ""                               # no lo ha activado: no molesta cada día
    copiar.configurar(sitio / "usb")
    copiar.respaldar(hoy())
    assert tareas.alerta(hoy(dias=1)) == ""
    ConfigRespaldo.objects.update(ultimo_error="No encuentro la carpeta del respaldo.")
    a = tareas.alerta(hoy(dias=3))
    assert "lunes 21 de diciembre" in a and "No encuentro" in a


def test_el_correo_trae_la_alerta(sitio, monkeypatch):
    from cuadre import correo
    monkeypatch.setattr(tareas, "alerta", lambda ahora=None: "El respaldo no se hace desde el lunes")
    assert "El respaldo no se hace" in correo.componer(correo.armar(hoy().date()))[1]


# --- PC nueva: lo primero es restaurar, no pisar la copia buena --------------------------------------------------
def test_pc_nueva_no_respalda_sola_hasta_decidir(sitio, cfg):
    un_cv()
    copiar.respaldar(hoy())
    ConfigRespaldo.objects.all().delete()                            # PC nueva, mismo USB
    c = copiar.configurar(sitio / "usb")
    assert c.por_decidir and not tareas.toca(c, hoy(23))
    copiar.respaldar(hoy(23))                                        # el dueño dijo «hacer respaldo ahora»
    assert not ConfigRespaldo.cargar().por_decidir


def test_carpeta_de_documentos_vacia_no_vacia_la_copia(sitio, cfg, settings):
    import shutil
    un_cv()
    copiar.respaldar(hoy())
    shutil.rmtree(settings.CARPETA_DOCUMENTOS)
    (settings.CARPETA_DOCUMENTOS / "Currículums").mkdir(parents=True)
    with pytest.raises(copiar.ErrorRespaldo, match="vacía"):
        copiar.respaldar(hoy(dias=1))
    assert list((copiar.localizar(cfg) / "Documentos").rglob("datos.json"))


def test_cambiar_solo_la_hora_no_pregunta_nada(sitio, cfg):
    copiar.respaldar(hoy())
    c = copiar.configurar(sitio / "usb")
    assert not c.por_decidir and c.ultimo_ok == hoy()
