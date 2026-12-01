from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from auditoria.models import ImpresionFuera, PeriodoSinVigilancia

pytestmark = pytest.mark.django_db
BANNER = "Hubo impresiones o escaneos fuera del sistema"


def fuera(n=1, paginas=3, fecha=None):
    return ImpresionFuera.objects.create(id_registro=n, fecha=fecha or timezone.now(), impresora="EPSON L355 Series",
                                         documento=f"doc{n}.docx", usuario="Caja", paginas=paginas)


def test_banner_aparece_con_impresiones_fuera(client):
    fuera()
    assert BANNER in client.get(reverse("consolas:lista")).content.decode()


def test_vigilante_apagado_sin_impresiones_no_da_alerta(client):
    """Suspender, apagar con inicio rápido o reiniciar dejan huecos; solo importa si algo se imprimió."""
    PeriodoSinVigilancia.objects.create(inicio=timezone.now() - timedelta(hours=1), fin=timezone.now())
    assert BANNER not in client.get(reverse("consolas:lista")).content.decode()


def test_banner_no_aparece_sin_pendientes(client):
    fuera().__class__.objects.update(revisado=True)
    assert BANNER not in client.get(reverse("consolas:lista")).content.decode()


def test_historial_lista_impresiones_fuera_y_paginas_de_hoy(client):
    fuera(1, 3); fuera(2, 4); fuera(3, 10, fecha=timezone.now() - timedelta(days=2))
    html = client.get(reverse("trabajos:historial")).content.decode()
    assert 'id="fuera"' in html and "doc1.docx" in html and "doc3.docx" in html
    assert "7 páginas hoy" in html


def test_empleado_no_puede_revisar(cliente_empleado):
    fuera()
    r = cliente_empleado.post(reverse("auditoria:revisar"))
    assert r.status_code == 403
    assert ImpresionFuera.objects.filter(revisado=False).count() == 1
    assert "Marcar como revisado" not in cliente_empleado.get(reverse("trabajos:historial")).content.decode()


def test_dueno_revisa_y_banner_desaparece(client):
    fuera()
    PeriodoSinVigilancia.objects.create(inicio=timezone.now() - timedelta(hours=1), fin=timezone.now())
    assert "Marcar como revisado" in client.get(reverse("trabajos:historial")).content.decode()
    r = client.post(reverse("auditoria:revisar"))
    assert r.status_code == 302
    assert BANNER not in client.get(reverse("consolas:lista")).content.decode()


def test_banner_lleva_a_la_pantalla_de_revision(client):
    fuera()
    assert 'href="/auditoria/"' in client.get(reverse("consolas:lista")).content.decode()


def test_pantalla_de_revision_lista_pendientes_con_botones(client):
    f = fuera(1)
    html = client.get(reverse("auditoria:lista")).content.decode()
    assert "doc1.docx" in html and reverse("auditoria:revisar_una", args=[f.pk]) in html
    assert "Marcar todo como revisado" in html


def test_dueno_revisa_una_sola(client):
    a, b = fuera(1), fuera(2)
    r = client.post(reverse("auditoria:revisar_una", args=[a.pk]))
    assert r.status_code == 302
    a.refresh_from_db(); b.refresh_from_db()
    assert a.revisado and not b.revisado


def test_empleado_ve_la_lista_sin_botones(cliente_empleado):
    f = fuera(1)
    html = cliente_empleado.get(reverse("auditoria:lista")).content.decode()
    assert "doc1.docx" in html and reverse("auditoria:revisar_una", args=[f.pk]) not in html
    assert cliente_empleado.post(reverse("auditoria:revisar_una", args=[f.pk])).status_code == 403
