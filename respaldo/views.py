import os
from datetime import time
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_time

from config.permisos import solo_dueno

from . import copiar, restaurar, tareas
from .models import ConfigRespaldo


def sugerencias() -> list[dict]:
    """USB conectados y carpetas de la nube que ya hay en esta PC, para no tener que escribir la ruta."""
    if os.name != "nt":
        return []
    import ctypes

    salida = []
    for u in copiar.unidades():
        if ctypes.windll.kernel32.GetDriveTypeW(str(u)) == 2:
            salida.append({"nombre": f"USB ({str(u)[:2]})", "ruta": str(u)})
        for nube in ("Mi unidad", "My Drive"):
            if (u / nube).is_dir():
                salida.append({"nombre": "Google Drive", "ruta": str(u / nube)})
    casa = Path.home()
    for nombre, carpeta in (("Google Drive", casa / "Mi unidad"), ("Google Drive", casa / "My Drive"),
                            ("OneDrive", Path(os.environ.get("OneDrive") or casa / "OneDrive"))):
        if carpeta.is_dir():
            salida.append({"nombre": nombre, "ruta": str(carpeta)})
    return salida


@login_not_required
def avance(request):
    """Sin sesión a propósito: al restaurar se cierran todas. Solo dice si sigue trabajando."""
    return JsonResponse({"en_curso": bool(tareas.haciendo)})


@solo_dueno
def inicio(request):
    cfg = ConfigRespaldo.cargar()
    ruta = None
    if request.method == "POST":
        accion = request.POST.get("accion")
        if accion == "guardar":
            ruta = request.POST.get("ruta", "")
            try:
                nueva = copiar.configurar(ruta, parse_time(request.POST.get("hora") or "") or time(20, 0))
            except (copiar.ErrorRespaldo, ValueError) as e:
                messages.error(request, str(e))
            else:
                if not nueva.por_decidir:
                    tareas.lanzar("respaldo", copiar.respaldar)
                return redirect("respaldo:inicio")
        elif accion == "ahora":
            if not tareas.lanzar("respaldo", copiar.respaldar):
                messages.info(request, "Ya hay un respaldo en marcha.")
            return redirect("respaldo:inicio")
        elif accion == "restaurar":
            archivo = request.POST.get("archivo", "")
            if (request.POST.get("confirmar") or "").strip().upper() != "RESTAURAR":
                messages.error(request, "No se restauró nada: falta escribir RESTAURAR para confirmar.")
            elif not tareas.lanzar("restaurar", restaurar.restaurar, archivo):
                messages.info(request, "Espera a que termine lo que está en marcha.")
            return redirect("respaldo:inicio")
        cfg = ConfigRespaldo.cargar()
    try:
        copiar.localizar(cfg)
        conectado = True
    except copiar.ErrorRespaldo:
        conectado = False
    atrasado = bool(cfg.ultimo_ok and timezone.now() - cfg.ultimo_ok > tareas.ATRASO)
    return render(request, "respaldo/inicio.html", {
        "cfg": cfg, "haciendo": tareas.haciendo, "conectado": conectado, "atrasado": atrasado,
        "ruta": ruta if ruta is not None else (str(Path(cfg.ruta).parent) if cfg.ruta else ""),
        "sugerencias": sugerencias(), "respaldos": restaurar.disponibles(cfg) if conectado else [],
        "mismo_disco": conectado and copiar.mismo_disco(cfg)})
