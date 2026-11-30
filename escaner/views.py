import os
import sys

from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import obtener_controlador, servicios
from .models import Escaneo, PaginaEscaneada

CALIDADES = [("200", "Documento (200 ppp)"), ("300", "Foto (300 ppp)")]


def _borrador(request):
    return Escaneo.objects.filter(usuario=request.user, estado="borrador").first()


def pantalla(request):
    dispositivos, error = [], None
    try:
        dispositivos = obtener_controlador().listar()
    except Exception as e:  # noqa: BLE001 — sin WIA o sin driver
        error = f"No se pudo consultar los escáneres de Windows ({e})."
    escaneo = _borrador(request)
    listo = None
    if request.GET.get("listo"):
        listo = Escaneo.objects.filter(pk=request.GET["listo"], estado="cobrado").first()
    return render(request, "escaner/pantalla.html", {
        "dispositivos": dispositivos, "error": error, "escaneo": escaneo, "listo": listo,
        "total": servicios.total(escaneo) if escaneo else None, "calidades": CALIDADES,
        "ultimo": request.session.get("escaner_opciones", {}),
    })


@require_POST
def escanear(request):
    color = request.POST.get("color") == "1"
    dpi = 300 if request.POST.get("calidad") == "300" else 200
    dispositivo = request.POST.get("dispositivo", "")
    request.session["escaner_opciones"] = {"dispositivo": dispositivo, "color": "1" if color else "0", "calidad": str(dpi)}
    try:
        img = obtener_controlador().escanear(dispositivo, color=color, dpi=dpi)
    except Exception as e:  # noqa: BLE001
        messages.error(request, f"No se pudo escanear: {e}. Revisa que el escáner esté encendido y con la tapa cerrada.")
        return redirect("escaner:pantalla")
    escaneo = _borrador(request) or Escaneo.objects.create(usuario=request.user, color=color, dpi=dpi)
    if escaneo.dpi != dpi or escaneo.color != color:
        escaneo.dpi, escaneo.color = dpi, color
        escaneo.save(update_fields=["dpi", "color"])
    servicios.agregar_pagina(escaneo, img)
    return redirect("escaner:pantalla")


@require_POST
def quitar(request, pk):
    hoja = get_object_or_404(PaginaEscaneada, pk=pk, escaneo__estado="borrador")
    escaneo = hoja.escaneo
    hoja.imagen.delete(save=False)
    hoja.delete()
    for i, h in enumerate(escaneo.hojas.all(), start=1):
        if h.numero != i:
            PaginaEscaneada.objects.filter(pk=h.pk).update(numero=i)
    return redirect("escaner:pantalla")


@require_POST
def descartar(request, pk):
    Escaneo.objects.filter(pk=pk, estado="borrador").update(estado="descartado")
    return redirect("escaner:pantalla")


@require_POST
def cobrar(request, pk):
    escaneo = get_object_or_404(Escaneo, pk=pk, estado="borrador")
    try:
        venta = servicios.cobrar(escaneo, request.POST.get("formato", "pdf"))
    except servicios.ArticuloFaltante as e:
        messages.error(request, str(e))
        return redirect("escaner:pantalla")
    except ValueError as e:
        messages.error(request, str(e))
        return redirect("escaner:pantalla")
    messages.info(request, f"Escaneo cobrado: {escaneo.paginas} página{'s' if escaneo.paginas != 1 else ''}, RD$ {venta.total:,.2f}")
    return redirect(f"{reverse('escaner:pantalla')}?listo={escaneo.pk}")


def descargar(request, pk):
    escaneo = get_object_or_404(Escaneo, pk=pk, estado="cobrado")
    ruta = servicios.ruta_archivo(escaneo)
    if not ruta.exists():
        raise Http404("El archivo ya no está en la carpeta de escaneos.")
    return FileResponse(open(ruta, "rb"), as_attachment=True, filename=ruta.name)


@require_POST
def abrir_carpeta(request, pk):
    escaneo = get_object_or_404(Escaneo, pk=pk, estado="cobrado")
    ruta = servicios.ruta_archivo(escaneo)
    if sys.platform == "win32" and ruta.exists():
        import subprocess

        subprocess.Popen(["explorer", "/select,", str(ruta)])  # abre la carpeta con el archivo marcado
    return redirect(f"{reverse('escaner:pantalla')}?listo={escaneo.pk}")
