"""Lo que solo el dueño hace en Currículums: precios, plantillas de Word y anular cobros."""

import io
from decimal import InvalidOperation

import fitz
from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from config.permisos import solo_dueno
from documentos import vistas as V

from .almacen import Curriculum
from .models import ConfigCurriculos, PlantillaWord


@solo_dueno
def precios(request):
    cfg = ConfigCurriculos.cargar()
    if request.method == "POST":
        try:
            hacer, actualizar = V.leer_precio(request.POST.get("precio_hacer")), V.leer_precio(request.POST.get("precio_actualizar"))
        except InvalidOperation:
            messages.error(request, "Escribe precios válidos (números de 0 en adelante).")
        else:
            cfg.precio_hacer, cfg.precio_actualizar = hacer, actualizar
            if "autores_negocio" in request.POST:
                nombres = []
                for n in request.POST.get("autores_negocio", "").split(","):
                    n = " ".join(n.split()).lower()[:60]
                    if n and n not in nombres:
                        nombres.append(n)
                cfg.autores_negocio = ",".join(nombres[:10])
            cfg.save()
            messages.success(request, "Precios del servicio guardados.")
            return redirect("curriculos:lista")
    return render(request, "curriculos/precios.html", {"cfg": cfg})


@solo_dueno
@require_POST
def anular_cobro(request, pk):
    return V.anular_cobro(request, Curriculum, pk, "curriculos:editar")


@solo_dueno
def miniatura_trabajo(request, pk):
    from trabajos.models import Trabajo

    trabajo = get_object_or_404(Trabajo, pk=pk)
    try:
        with fitz.open(trabajo.ruta_normalizada) as doc:
            png = doc[0].get_pixmap(dpi=40).tobytes("png")
    except Exception:
        raise Http404("El archivo ya no está en la PC.")
    return HttpResponse(png, content_type="image/png")

MARCAS = [
    ("{{ nombre }}", "Nombre completo"), ("{{ puesto }}", "Puesto que busca"), ("{{ telefono }}", "Teléfono"),
    ("{{ correo }}", "Correo"), ("{{ direccion }}", "Dirección"), ("{{ nacimiento }}", "Fecha de nacimiento"),
    ("{{ perfil }}", "Perfil"), ("{{ foto }}", "Foto (en un párrafo solo)"),
    ("{%p for e in experiencia %} … {%p endfor %}", "Repite por cada trabajo: {{ e.puesto }}, {{ e.empresa }}, {{ e.fechas }}"),
    ("{%p for l in e.logros %} … {%p endfor %}", "Logros de ese trabajo (dentro del anterior): {{ l }}"),
    ("{%p for e in estudios %} … {%p endfor %}", "Repite por estudio: {{ e.titulo }}, {{ e.institucion }}, {{ e.fechas }}"),
    ("{{ habilidades|join(', ') }}", "Habilidades separadas por coma"),
    ("{%p for i in idiomas %} … {%p endfor %}", "Repite por idioma: {{ i.idioma }}, {{ i.nivel }}"),
    ("{%p for r in referencias %} … {%p endfor %}", "Repite por referencia: {{ r.nombre }}, {{ r.empresa }}, {{ r.telefono }}"),
]


@solo_dueno
def plantillas(request):
    error = None
    if request.method == "POST":
        nombre, archivo = V.nombre_plantilla(request), request.FILES.get("archivo")
        if not nombre or not archivo:
            error = "Ponle un nombre y elige el archivo de Word (.docx)."
        elif not (error := V.subir_plantilla(PlantillaWord(nombre=nombre), archivo, "plantilla")):
            messages.success(request, f"Plantilla «{nombre}» agregada. Ya aparece en el editor de currículums.")
            return redirect("curriculos:plantillas")
    return render(request, "curriculos/plantillas.html", {
        "plantillas": PlantillaWord.objects.all(), "error": error, "marcas": MARCAS}, status=200)


@solo_dueno
@require_POST
def plantilla_borrar(request, pk):
    return V.borrar_plantilla(request, PlantillaWord, pk, Curriculum, "curriculos:plantillas")


def plantilla_ejemplo(request):
    from docx import Document
    from docx.shared import Pt

    d = Document()
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(11)
    d.add_heading("{{ nombre }}", 0)
    d.add_paragraph("{{ puesto }}")
    d.add_paragraph("{{ telefono }} · {{ correo }} · {{ direccion }}{% if nacimiento %} · Nac. {{ nacimiento }}{% endif %}")
    d.add_paragraph("{{ foto }}")
    d.add_heading("Perfil", 1)
    d.add_paragraph("{{ perfil }}")
    d.add_heading("Experiencia", 1)
    d.add_paragraph("{%p for e in experiencia %}")
    d.add_paragraph("{{ e.puesto }} — {{ e.empresa }} ({{ e.fechas }})")
    d.add_paragraph("{%p for l in e.logros %}")
    d.add_paragraph("• {{ l }}")
    d.add_paragraph("{%p endfor %}")
    d.add_paragraph("{%p endfor %}")
    d.add_heading("Estudios", 1)
    d.add_paragraph("{%p for e in estudios %}")
    d.add_paragraph("{{ e.titulo }} — {{ e.institucion }} ({{ e.fechas }})")
    d.add_paragraph("{%p endfor %}")
    d.add_paragraph("{%p if habilidades %}")
    d.add_heading("Habilidades", 1)
    d.add_paragraph("{{ habilidades|join(', ') }}")
    d.add_paragraph("{%p endif %}")
    d.add_paragraph("{%p if idiomas %}")
    d.add_heading("Idiomas", 1)
    d.add_paragraph("{%p for i in idiomas %}")
    d.add_paragraph("{{ i.idioma }}: {{ i.nivel }}")
    d.add_paragraph("{%p endfor %}")
    d.add_paragraph("{%p endif %}")
    d.add_paragraph("{%p if referencias %}")
    d.add_heading("Referencias", 1)
    d.add_paragraph("{%p for r in referencias %}")
    d.add_paragraph("{{ r.nombre }} — {{ r.empresa }}, {{ r.telefono }}")
    d.add_paragraph("{%p endfor %}")
    d.add_paragraph("{%p endif %}")
    b = io.BytesIO()
    d.save(b)
    b.seek(0)
    return FileResponse(b, as_attachment=True, filename="Plantilla de ejemplo.docx", content_type=V.DOCX)
