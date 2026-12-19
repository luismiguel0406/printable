import shutil
from pathlib import Path

from django.contrib import messages
from django.shortcuts import redirect, render

from config.permisos import solo_dueno

from . import carpeta
from .models import ConfigDocumentos

COLECCIONES = ("Currículums", "Cartas")


@solo_dueno
def cambiar_carpeta(request):
    actual = carpeta.raiz()
    if request.method == "POST":
        nueva = Path((request.POST.get("ruta") or "").strip().strip('"'))
        if not nueva.is_absolute():
            messages.error(request, "Escribe la ruta completa de la carpeta, por ejemplo C:\\Users\\Public\\Documents\\Printable.")
        elif nueva == actual:
            messages.info(request, "Esa ya es la carpeta de los documentos.")
            return redirect("documentos")
        elif any((nueva / c).exists() and any((nueva / c).iterdir()) for c in COLECCIONES):
            messages.error(request, "Esa carpeta ya tiene currículums o cartas. Elige una carpeta vacía o nueva.")
        else:
            try:
                nueva.mkdir(parents=True, exist_ok=True)
                prueba = nueva / ".printable-prueba"
                prueba.write_text("ok", "utf-8")
                prueba.unlink()
                movidos = 0
                for c in COLECCIONES:
                    if (actual / c).is_dir():
                        shutil.move(str(actual / c), str(nueva / c))
                        movidos += 1
            except OSError as e:
                messages.error(request, f"No se pudo usar esa carpeta ({e.strerror or e}). Revisa que exista y que se pueda escribir en ella.")
            else:
                cfg = ConfigDocumentos.cargar()
                cfg.ruta = str(nueva)
                cfg.save()
                messages.success(request, f"Listo: los documentos ahora se guardan en {nueva}."
                                 + (" Los que ya había fueron movidos ahí." if movidos else ""))
                return redirect("documentos")
    return render(request, "documentos/carpeta.html", {"actual": actual})


@solo_dueno
def importar_viejos(request):
    from . import importar

    if request.method == "POST" and not importar.en_curso():
        origen = Path((request.POST.get("ruta") or "").strip().strip('"'))
        if not origen.is_absolute() or not origen.is_dir():
            messages.error(request, "No encuentro esa carpeta. Escribe la ruta completa, por ejemplo C:\\Users\\Luis\\Documents\\Currículums viejos.")
        elif origen == carpeta.raiz() or carpeta.raiz() in origen.parents:
            messages.error(request, "Esa es la carpeta donde Printable ya guarda los documentos. Elige la carpeta vieja.")
        else:
            importar.empezar(origen)
            return redirect("documentos_importar")
    estado = importar.leer_estado()
    plantilla = "documentos/_importar_estado.html" if request.headers.get("HX-Request") else "documentos/importar.html"
    return render(request, plantilla, {"estado": estado, "en_curso": importar.en_curso()})
