"""Restaurar de verdad: dos «PC» (dos carpetas de datos), respaldo en una y restauración en la otra."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]


def correr(datos, codigo):
    env = {**os.environ, "PRINTABLE_DATOS": str(datos), "DJANGO_SETTINGS_MODULE": "config.settings",
           "IMPRESORA_BACKEND": "falso", "ESCANER_BACKEND": "falso", "OCR_BACKEND": "falso", "PYTHONIOENCODING": "utf-8",
           "PYTHONUTF8": "1"}
    env.pop("DJANGO_SECRET_KEY", None)
    if os.name == "nt":
        env["PUBLIC"] = str(datos)
    pre = ("import django; django.setup()\n"
           "from django.core.management import call_command; call_command('migrate', verbosity=0)\n"
           "import json\nfrom django.contrib.auth.models import User\nfrom respaldo import copiar, restaurar\n"
           "from respaldo.models import ConfigRespaldo\nfrom curriculos import almacen, datos as D\n")
    r = subprocess.run([sys.executable, "-c", pre + codigo], cwd=RAIZ, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.fixture
def respaldo(tmp_path):
    usb = tmp_path / "usb"; usb.mkdir()
    a = correr(tmp_path / "pc1", f"""
User.objects.create_superuser('luis','','clave-larga-1')
from papeleria.models import Articulo; Articulo.objects.create(nombre='Regla azul', precio=15)
from trabajos.models import Trabajo
from cuadre.models import ConfigCuadre; ConfigCuadre.objects.create(pk=1, clave_guardada=True, remitente='a@gmail.com')
from django.contrib.sessions.backends.db import SessionStore; SessionStore().create()
cv = almacen.crear(cliente='Ana', datos={{**D.vacio(), 'nombre':'Ana'}})
from curriculos import sello
copiar.configurar({str(usb)!r}); copiar.respaldar()
from respaldo.restaurar import disponibles
print(json.dumps(dict(cv=cv.pk, ficha=sello.ficha(cv.pk), zip=disponibles(ConfigRespaldo.cargar())[0]['archivo'])))""")
    return tmp_path, usb, a


def test_pc_nueva(respaldo):
    tmp, usb, a = respaldo
    r = correr(tmp / "pc2", f"""
User.objects.create_superuser('nuevo','','clave-larga-2')
from auditoria.models import Latido
from django.utils import timezone
ahora = timezone.now(); Latido.objects.update_or_create(pk=1, defaults=dict(ultimo=ahora, eventos_hasta=ahora))
copiar.configurar({str(usb)!r})
res = restaurar.restaurar({a['zip']!r})
from papeleria.models import Articulo
from cuadre.models import ConfigCuadre
print(json.dumps(dict(usuarios=list(User.objects.values_list('username', flat=True)),
  articulos=list(Articulo.objects.filter(nombre__startswith='Regla').values_list('nombre', flat=True)), cvs=[c.cliente for c in almacen.todos()],
  clave=ConfigCuadre.cargar().clave_guardada, remitente=ConfigCuadre.cargar().remitente,
  sesiones=__import__('django.contrib.sessions.models', fromlist=['Session']).Session.objects.count(),
  latido=Latido.obtener().ultimo == ahora, ruta=ConfigRespaldo.cargar().ruta, res=res)))""")
    assert r["usuarios"] == ["luis"] and r["articulos"] == ["Regla azul"] and r["cvs"] == ["Ana"]
    assert r["sesiones"] == 0
    assert r["clave"] is False and r["remitente"] == "a@gmail.com"      # la contraseña de Gmail no viaja: hay que ponerla
    assert r["latido"] is True                                            # no inventa días «sin vigilancia»
    assert r["ruta"].startswith(str(usb)) and r["res"]["documentos"] == 1
    # tras reiniciar, los currículums ya impresos se siguen reconociendo
    f = correr(tmp / "pc2", f"from curriculos import sello\nprint(json.dumps(sello.ficha({a['cv']!r})))")
    assert f == a["ficha"]


def test_misma_pc_guarda_lo_de_ahora_y_no_pisa_documentos(respaldo):
    tmp, usb, a = respaldo
    r = correr(tmp / "pc1", f"""
from papeleria.models import Articulo; Articulo.objects.create(nombre='Regla roja', precio=10)
cv = almacen.obtener({a['cv']!r}); cv.cliente='Ana Nueva'; cv.datos['nombre']='Ana Nueva'; cv.save()
restaurar.restaurar({a['zip']!r})
from django.conf import settings
print(json.dumps(dict(articulos=list(Articulo.objects.filter(nombre__startswith='Regla').values_list('nombre', flat=True)), cvs=[c.cliente for c in almacen.todos()],
   antes=len(list((settings.DATOS_DIR/'antes de restaurar').glob('*.zip'))))))""")
    assert r == {"articulos": ["Regla azul"], "cvs": ["Ana Nueva"], "antes": 1}


def test_rechaza_zip_dañado_y_de_version_mas_nueva(respaldo):
    tmp, usb, a = respaldo
    z = next(usb.rglob("Printable *.zip"))
    r = correr(tmp / "pc1", f"""
import zipfile, sqlite3, shutil, pathlib
z = pathlib.Path({str(z)!r}); mal = z.with_name('Printable 2020-01-01 0000.zip'); mal.write_bytes(b'nada')
nueva = z.with_name('Printable 2020-01-02 0000.zip'); d = pathlib.Path({str(tmp)!r})/'t'; d.mkdir()
zipfile.ZipFile(z).extract('db.sqlite3', d)
c = sqlite3.connect(d/'db.sqlite3'); c.execute("insert into django_migrations(app,name,applied) values('papeleria','9999_futura','2030-01-01')"); c.commit(); c.close()
with zipfile.ZipFile(nueva,'w') as f: f.write(d/'db.sqlite3','db.sqlite3')
out=[]
for n in (mal.name, nueva.name, '../../otro.zip'):
    try: restaurar.restaurar(n)
    except copiar.ErrorRespaldo as e: out.append(str(e))
print(json.dumps(dict(out=out, usuarios=User.objects.count())))""")
    assert "dañado" in r["out"][0] and "más nueva" in r["out"][1] and len(r["out"]) == 3 and r["usuarios"] == 1


def test_el_aviso_de_restaurado_se_quita_con_el_siguiente_respaldo(respaldo):
    tmp, usb, a = respaldo
    r = correr(tmp / "pc1", f"""
restaurar.restaurar({a['zip']!r}); antes = ConfigRespaldo.cargar().restaurado
copiar.respaldar(); print(json.dumps([antes, ConfigRespaldo.cargar().restaurado]))""")
    assert "No faltaba ningún documento. Reinicia" in r[0] and r[1] == ""
