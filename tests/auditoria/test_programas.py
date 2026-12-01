from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from auditoria import programas, servicios
from auditoria.models import ProgramaFuera

TASKLIST = '''"System Idle Process","0","Services","0","8 K","Unknown","NT AUTHORITY\\SYSTEM","5:00:00","N/D"
"EpsonScan2.exe","4120","Console","1","35.120 K","Running","PC-CAJA\\Caja","0:00:02","Epson Scan 2"
"WINWORD.EXE","5000","Console","1","90.000 K","Running","PC-CAJA\\Caja","0:00:10","Documento1 - Word"
'''


def test_parsear_tasklist():
    assert programas.parsear_tasklist(TASKLIST) == [
        ("System Idle Process", "NT AUTHORITY\\SYSTEM"), ("EpsonScan2.exe", "PC-CAJA\\Caja"), ("WINWORD.EXE", "PC-CAJA\\Caja")]


def test_detecta_cada_apertura_una_vez():
    procesos = programas.parsear_tasklist(TASKLIST)
    nuevas, abiertos = programas.nuevas_aperturas(procesos, set())
    assert nuevas == [("Epson Scan 2", "PC-CAJA\\Caja")] and abiertos == {"epsonscan2.exe"}
    assert programas.nuevas_aperturas(procesos, abiertos)[0] == []          # sigue abierto: no se repite
    _, abiertos = programas.nuevas_aperturas([], abiertos)                  # lo cerraron
    assert programas.nuevas_aperturas(procesos, abiertos)[0] == [("Epson Scan 2", "PC-CAJA\\Caja")]


def test_lista_ampliable(tmp_path):
    (tmp_path / "programas_escaneo.txt").write_text("# otros\nMiScan.exe\n", encoding="utf-8")
    nuevas, _ = programas.nuevas_aperturas([("miscan.EXE", "Caja")], set(), programas.cargar(tmp_path))
    assert nuevas == [("MiScan.exe", "Caja")]


@pytest.mark.django_db
def test_auditor_registra_escaneo_fuera():
    from auditoria.motor import Auditor

    lector = lambda desde: "<Eventos></Eventos>"  # noqa: E731
    procesos = [[("EpsonScan2.exe", "PC\\Caja")]]
    a = Auditor(lector, procesos=lambda: procesos[0])
    a.arrancar()
    a.ciclo()  # sigue abierto: una sola fila
    assert ProgramaFuera.objects.count() == 1
    f = ProgramaFuera.objects.get()
    assert (f.programa, f.usuario) == ("Epson Scan 2", "PC\\Caja")
    assert servicios.pendientes() == 1


@pytest.mark.django_db
def test_pantalla_lista_escaneos_fuera_y_se_revisan(client, cliente_empleado):
    f = ProgramaFuera.objects.create(fecha=timezone.now() - timedelta(minutes=5), programa="Epson Scan 2", usuario="PC\\Caja")
    html = client.get(reverse("auditoria:lista")).content.decode()
    assert "Epson Scan 2" in html and reverse("auditoria:revisar_programa", args=[f.pk]) in html
    assert "impresiones o escaneos fuera del sistema" in client.get("/").content.decode().lower()
    assert cliente_empleado.post(reverse("auditoria:revisar_programa", args=[f.pk])).status_code == 403
    client.post(reverse("auditoria:revisar_programa", args=[f.pk]))
    f.refresh_from_db()
    assert f.revisado and servicios.pendientes() == 0
