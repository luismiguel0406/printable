from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse
from django.shortcuts import redirect, render

from config.permisos import solo_dueno

from . import servicio
from .models import ConfigActualizacion


@login_not_required
def estado(request):
    """La pantalla pregunta aquí mientras espera a que Printable vuelva con la versión nueva."""
    return JsonResponse({"version": servicio.version_actual(), **servicio.estado()})


@solo_dueno
def inicio(request):
    if request.method == "POST":
        if request.POST.get("accion") == "buscar":
            servicio.buscar()
        elif request.POST.get("accion") == "instalar":
            servicio.lanzar()
        return redirect("actualizar")
    return render(request, "actualizar/inicio.html", {
        "cfg": ConfigActualizacion.cargar(), "nueva": servicio.disponible(), "actual": servicio.version_actual(),
        "estado": servicio.estado()})
