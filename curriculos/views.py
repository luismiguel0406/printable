import re
from pathlib import Path

import fitz
from django.contrib import messages
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from documentos import vistas as V
from trabajos import servicios
from trabajos.conversion import ArchivoNoValido

from . import almacen, pdf, sello, word
from . import cobro as C
from . import datos as D
from . import editor as E
from .almacen import Curriculum
from .editor import opciones_plantilla, ruta_word
from .identificar import registrar
from .models import CobroCurriculum, ConfigCurriculos, HuellaDocumento
from .plantillas import render as render_hoja


def lista(request):
    q = request.GET.get("q", "").strip()[:60]
    cvs = almacen.todos()
    if q:
        cvs = [cv for cv in cvs if q.lower() in cv.cliente.lower() or q in cv.telefono]
    cvs = cvs[:200]
    lote, nombres = C.estados(cvs), opciones_plantilla()
    for cv in cvs:
        cv.estado_cobro = lote[cv.pk]
        cv.nombre_plantilla = nombres.get(cv.plantilla, cv.plantilla)
    return render(request, "curriculos/lista.html", {"cvs": cvs, "q": q})


# --- Editor -------------------------------------------------------------------------
def nuevo(request):
    if request.method != "POST":
        return E.pantalla(request, None)
    cv, error = E.guardar(request, None)
    if error:
        return E.pantalla(request, cv, error)
    accion = request.POST.get("accion")
    if accion == "cobrar":
        return cobrar(request, cv.pk, ya_guardado=True)
    if accion in ("enviar", "descargar"):
        return (enviar if accion == "enviar" else descargar)(request, cv.pk, ya_guardado=True)
    messages.success(request, f"Currículum de {cv.cliente} guardado.")
    return redirect("curriculos:editar", cv.pk)


def editar(request, pk):
    cv = almacen.obtener_o_404(pk)
    if request.method != "POST":
        return E.pantalla(request, cv)
    cv, error = E.guardar(request, cv)
    if error:
        return E.pantalla(request, cv, error)
    messages.success(request, f"Currículum de {cv.cliente} guardado.")
    return redirect("curriculos:editar", cv.pk)


def urls_de(cv: Curriculum) -> dict:
    return {n: reverse(f"curriculos:{n}", args=[cv.pk]) for n in ("editar", "enviar", "descargar", "descargar_word", "audios", "cobrar")}


@require_POST
def autoguardar(request):
    """Guardado automático del editor (sin la foto: esa se guarda con el botón)."""
    cv = almacen.obtener(request.POST.get("cv"))
    if cv is None and not D.limpiar(request.POST)["nombre"]:
        return JsonResponse({"pk": None})
    cv = E.llenar(cv, request)
    return JsonResponse({"pk": cv.pk, "urls": urls_de(cv), "hora": timezone.localtime(cv.actualizado).strftime("%I:%M %p").lstrip("0")})


@require_POST
def vista(request):
    foto = request.POST.get("foto_url", "")
    if not (foto.startswith("blob:") or re.match(r"^/curriculos/[0-9A-Z]{1,12}/foto/", foto)):
        foto = ""
    clave, datos, cv = E.plantilla_elegida(request.POST), D.limpiar(request.POST), almacen.obtener(request.POST.get("cv"))
    if plantilla_word := ruta_word(clave):
        html = V.vista_word(plantilla_word, datos, Path(cv.foto.path) if cv and cv.foto else None)
    else:
        html = render_hoja(datos, clave, foto_url=foto)
    return V.vista_previa(html, cobrado=cv is not None and C.estado(cv).al_dia)


def foto(request, pk):
    cv = almacen.obtener_o_404(pk)
    return V.archivo(cv.foto and cv.foto.path, "Sin foto.")


def original(request, pk):
    return V.original(almacen.obtener_o_404(pk))


# --- Cobro, impresión y Word ---------------------------------------------------------
def _falta_cobro(request, cv):
    return V.falta_cobro(request, C.estado(cv), C.huella(cv), "el servicio", ("curriculos:editar", cv.pk))


@require_POST
def cobrar(request, pk, ya_guardado=False):
    cv = almacen.obtener_o_404(pk)
    if not ya_guardado:
        cv, error = E.guardar(request, cv)
        if error:
            return E.pantalla(request, cv, error)
    try:
        hecho = C.cobrar(cv, request.user)
    except C.SinPrecio as e:
        messages.error(request, str(e))
        return redirect("curriculos:editar", cv.pk)
    if hecho:
        messages.success(request, f"Servicio de currículum cobrado: RD$ {hecho.total:,.2f}. Ya puedes imprimirlo o descargarlo.")
    else:
        messages.info(request, "Este currículum ya está cobrado.")
    return redirect("curriculos:editar", cv.pk)


def _word(cv: Curriculum, plantilla: Path, destino: Path) -> Path:
    return word.llenar(plantilla, cv.datos, Path(cv.foto.path) if cv.foto else None, destino, ref=sello.ficha(cv.pk))


def _pdf(cv: Curriculum) -> tuple[Path, int]:
    destino = V.ruta_pdf_nuevo("curriculum", cv)
    if plantilla := ruta_word(cv.plantilla):
        V.pdf_desde_word(destino, lambda docx: _word(cv, plantilla, docx))
    else:
        foto = Path(cv.foto.path).as_uri() if cv.foto else ""
        pdf.html_a_pdf(render_hoja(cv.datos, cv.plantilla, foto_url=foto, para_pdf=True), destino)
    sello.sellar(destino, cv.pk)
    registrar(destino, curriculum=cv)
    V.copia_en_carpeta(cv, destino, f"Currículum - {almacen.nombre_valido(cv.cliente)}")
    with fitz.open(destino) as doc:
        return destino, doc.page_count


def _aviso_paginas(request, paginas):
    if paginas > 1:
        messages.warning(request, f"El currículum salió en {paginas} hojas. Acorta algún texto si debe caber en una.")


@require_POST
def enviar(request, pk, ya_guardado=False):
    cv = almacen.obtener_o_404(pk)
    if not ya_guardado:
        cv, error = E.guardar(request, cv)
        if error:
            return E.pantalla(request, cv, error)
    if bloqueo := _falta_cobro(request, cv):
        return bloqueo
    try:
        ruta, paginas = _pdf(cv)
        trabajo = servicios.crear_trabajo_desde(ruta, f"Currículum {cv.cliente}.pdf", "subido")
    except (pdf.ErrorPDF, ArchivoNoValido) as e:
        messages.error(request, str(e))
        return redirect("curriculos:editar", cv.pk)
    _aviso_paginas(request, paginas)
    return redirect(f"{reverse('trabajos:imprimir')}?trabajo={trabajo.pk}")


@require_POST
def descargar(request, pk, ya_guardado=False):
    cv = almacen.obtener_o_404(pk)
    if not ya_guardado:
        cv, error = E.guardar(request, cv)
        if error:
            return E.pantalla(request, cv, error)
    if bloqueo := _falta_cobro(request, cv):
        return bloqueo
    try:
        ruta, paginas = _pdf(cv)
    except pdf.ErrorPDF as e:
        messages.error(request, str(e))
        return redirect("curriculos:editar", cv.pk)
    return FileResponse(open(ruta, "rb"), as_attachment=True, filename=f"Currículum {cv.cliente}.pdf",
                        content_type="application/pdf")


@require_POST
def descargar_word(request, pk):
    cv, error = E.guardar(request, almacen.obtener_o_404(pk))
    plantilla_word = ruta_word(cv.plantilla)
    if error or not plantilla_word:
        messages.error(request, error or "Elige una plantilla de Word para descargar el Word lleno.")
        return redirect("curriculos:editar", cv.pk)
    if bloqueo := _falta_cobro(request, cv):
        return bloqueo
    destino = cv.carpeta / f"Currículum - {almacen.nombre_valido(cv.cliente)}.docx"
    try:
        _word(cv, plantilla_word, destino)
    except word.ErrorPlantilla as e:
        messages.error(request, str(e))
        return redirect("curriculos:editar", cv.pk)
    return FileResponse(open(destino, "rb"), as_attachment=True, filename=f"Currículum {cv.cliente}.docx", content_type=V.DOCX)


# --- Currículums que llegan a Imprimir sin pasar por aquí ---------------------------------
@require_POST
def decidir(request, pk):
    from trabajos.models import Trabajo

    trabajo = get_object_or_404(Trabajo, pk=pk)
    url = f"{reverse('trabajos:imprimir')}?trabajo={trabajo.pk}"
    opcion = request.POST.get("opcion")
    if trabajo.curriculum_estado != "pendiente" or opcion not in ("trajo", "cobrar"):
        return redirect(url)
    from .identificar import identificar

    r = identificar(Path(trabajo.ruta_normalizada), Path(trabajo.archivo.path) if trabajo.archivo else None)
    usuario = request.user if request.user.is_authenticated else None
    cambios = {"curriculum_por": usuario, "curriculum_cuando": timezone.now(), "curriculum_tipo": r.tipo,
               "curriculum_reconocido": r.reconocido, "curriculum_codigo": r.curriculum.pk if r.curriculum else ""}
    if not r.tipo:
        cambios["curriculum_estado"] = "printable"
        messages.info(request, "Este currículum ya está pagado. Ya puedes imprimirlo.")
    elif opcion == "trajo":
        if (r.reconocido or trabajo.curriculum_del_negocio) and not request.user.is_superuser:
            Trabajo.objects.filter(pk=trabajo.pk).update(curriculum_tipo=r.tipo, curriculum_reconocido=r.reconocido,
                                                         curriculum_codigo=r.curriculum.pk if r.curriculum else "")
            messages.error(request, "Esa opción no está disponible para este documento.")
            return redirect(url)
        cambios["curriculum_estado"] = "trajo"
        messages.info(request, "Anotado: el cliente trajo el currículum hecho. Ya puedes imprimirlo.")
    else:
        precio = ConfigCurriculos.cargar().precio(r.tipo)
        if precio <= 0:
            messages.error(request, C.SIN_PRECIO)
            return redirect(url)
        cobro_ = CobroCurriculum.objects.create(curriculum_codigo=r.curriculum.pk if r.curriculum else "",
                                                documento=trabajo.nombre_original[:255], tipo=r.tipo,
                                                total=precio, usuario=usuario, telefono=r.telefono, correo=r.correo)
        HuellaDocumento.objects.create(huella=r.huella, cobro=cobro_)
        cambios.update(curriculum_estado="cobrado", curriculum_cobro=cobro_)
        messages.success(request, f"Servicio de currículum cobrado: RD$ {precio:,.2f}. Ya puedes imprimirlo.")
    Trabajo.objects.filter(pk=trabajo.pk).update(**cambios)
    return redirect(url)
