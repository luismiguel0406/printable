from django.contrib import messages
from django.shortcuts import redirect, render

from config.permisos import solo_dueno
from cuadre import secreto

from .models import ConfigIA


@solo_dueno
def configurar(request):
    config = ConfigIA.cargar()
    if request.method == "POST":
        accion = request.POST.get("accion", "guardar")
        if accion == "probar":
            ConfigIA.objects.filter(pk=config.pk).update(prueba_pedida=True, prueba_resultado="")
            messages.info(request, "Probando la conexión con Gemini…")
        elif accion == "quitar":
            secreto.guardar_pendiente("", nombre="gemini")
            messages.info(request, "Clave quitada. Los audios quedarán en espera hasta que pongas otra.")
        elif clave := "".join((request.POST.get("clave") or "").split()):
            secreto.guardar_pendiente(clave, nombre="gemini")
            messages.success(request, "Clave guardada. Printable la está probando…")
        else:
            messages.error(request, "Pega la clave de Gemini.")
        return redirect("documentos_ia")
    from pathlib import Path

    from django.conf import settings

    esperando = (Path(settings.DATOS_DIR) / "gemini_pendiente.txt").exists()
    plantilla = "ia/_estado.html" if request.headers.get("HX-Request") else "ia/configurar.html"
    return render(request, plantilla, {"config": config, "esperando": esperando,
                                       "probando": esperando or config.prueba_pedida})
