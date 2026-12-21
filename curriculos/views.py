import re
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_image_file_extension
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.http import require_POST
from PIL import Image, UnidentifiedImageError

from trabajos import servicios
from trabajos.conversion import ArchivoNoValido

from . import datos as D
from . import pdf
from config.permisos import solo_dueno

from . import cobro as C
from . import sello, transcribir, word
from .identificar import registrar
from . import almacen
from .almacen import Curriculum
from .models import ConfigCurriculos, CobroCurriculum, HuellaDocumento, PlantillaWord
from .plantillas import PLANTILLAS, render as render_hoja

HABILIDADES_COMUNES = ["Servicio al cliente", "Trabajo en equipo", "Responsable", "Puntual", "Excel", "Word",
                       "Manejo de caja", "Ventas", "Atención telefónica", "Facturación", "Organización", "Comunicación",
                       "Redes sociales", "Aprendizaje rápido"]
FILAS_MINIMAS = {"experiencia": 2, "estudios": 2, "idiomas": 2, "referencias": 2}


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


# Plantillas de Word que trajo Luis: vienen con Printable y no se pueden borrar desde la pantalla.
CARPETA_WORD = Path(__file__).resolve().parent / "plantillas_word"
WORD_FABRICA = {"word-sencilla": ("Sencilla", "sencilla.docx"), "word-circulo": ("Círculo azul", "circulo.docx"),
                "word-franja": ("Franja azul", "franja.docx")}


def opciones_plantilla() -> dict:
    return {**PLANTILLAS, **{k: n for k, (n, _a) in WORD_FABRICA.items()},
            **{p.clave: p.nombre for p in PlantillaWord.objects.all()}}


def ruta_word(clave: str) -> Path | None:
    if clave in WORD_FABRICA:
        return CARPETA_WORD / WORD_FABRICA[clave][1]
    p = _word(clave)
    return Path(p.archivo.path) if p else None


def _plantilla(post) -> str:
    p = post.get("plantilla", "")
    return p if p in opciones_plantilla() else "clasica"


def _word(clave: str) -> PlantillaWord | None:
    if not clave.startswith("word-"):
        return None
    return PlantillaWord.objects.filter(pk=clave[5:]).first() if clave[5:].isdigit() else None


def _foto_valida(archivo) -> str | None:
    """Devuelve un mensaje de error si la foto no sirve."""
    if archivo.size > 8 * 1024 * 1024:
        return "La foto pesa más de 8 MB."
    try:
        validate_image_file_extension(archivo)
        Image.open(archivo).verify()
        archivo.seek(0)
    except (ValidationError, UnidentifiedImageError, OSError):
        return "La foto no es una imagen válida (usa JPG o PNG)."
    return None


def _guardar(request, cv: Curriculum | None) -> tuple[Curriculum, str | None]:
    datos = D.limpiar(request.POST)
    cv = cv or Curriculum(usuario=request.user if request.user.is_authenticated else None)
    cv.datos, cv.plantilla = datos, _plantilla(request.POST)
    cv.cliente = datos["nombre"] or cv.cliente or "Sin nombre"
    cv.telefono = datos["telefono"]
    error = None
    cv.save()
    if request.POST.get("quitar_foto") and cv.foto:
        cv.quitar_foto()
    if archivo := request.FILES.get("foto"):
        error = _foto_valida(archivo)
        if not error:
            cv.poner_foto(archivo)
    return cv, error


def _filas(datos: dict) -> dict:
    """Las listas con al menos un par de filas vacías para escribir."""
    filas = {}
    for lista, minimo in FILAS_MINIMAS.items():
        actuales = [dict(f) for f in datos.get(lista) or []]
        for f in actuales:
            if "logros" in f:
                f["logros_texto"] = "\n".join(f["logros"])
        filas[lista] = actuales + [{}] * max(minimo - len(actuales), 1)
    return filas


def _editor(request, cv: Curriculum | None, error=None, status=200):
    datos = cv.datos if cv else D.vacio()
    if request.method == "POST":
        datos = D.limpiar(request.POST)
    return render(request, "curriculos/editor.html", {
        "cv": cv, "d": datos, "filas": _filas(datos), "plantillas": opciones_plantilla(),
        "habilidades_texto": "\n".join(datos.get("habilidades") or []),
        "habilidades_comunes": HABILIDADES_COMUNES,
        **(_panel_contexto(cv) if cv else {}),
        "ia": _ia_contexto(cv) if cv else None,
        "cobro": C.estado(cv) if cv else None, "config_cv": ConfigCurriculos.cargar(),
        "plantilla": _plantilla(request.POST) if request.method == "POST" else (cv.plantilla if cv else "clasica"),
        "error": error,
    }, status=status)


def nuevo(request):
    if request.method != "POST":
        return _editor(request, None)
    cv, error = _guardar(request, None)
    if error:
        return _editor(request, cv, error)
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
        return _editor(request, cv)
    cv, error = _guardar(request, cv)
    if error:
        return _editor(request, cv, error)
    messages.success(request, f"Currículum de {cv.cliente} guardado.")
    return redirect("curriculos:editar", cv.pk)


@require_POST
def vista(request):
    foto = request.POST.get("foto_url", "")
    if not (foto.startswith("blob:") or re.match(r"^/curriculos/[0-9A-Z]{1,12}/foto/", foto)):
        foto = ""
    clave = _plantilla(request.POST)
    if plantilla_word := ruta_word(clave):
        cv = almacen.obtener(request.POST.get("cv"))
        try:
            html = word.vista_png(plantilla_word, D.limpiar(request.POST),
                                  Path(cv.foto.path) if cv and cv.foto else None)
        except word.ErrorPlantilla as e:
            html = f'<p style="font:16px sans-serif;padding:2rem;color:#b3261e">{escape(str(e))}</p>'
        return HttpResponse(_con_marca(html, cv), content_type="text/html; charset=utf-8")
    html = render_hoja(D.limpiar(request.POST), clave, foto_url=foto)
    return HttpResponse(_con_marca(html, almacen.obtener(request.POST.get("cv"))), content_type="text/html; charset=utf-8")


def _con_marca(html: str, cv) -> str:
    """Sin cobrar, la vista previa lleva la marca de agua: una captura no le sirve al cliente."""
    from documentos.marca import marcar

    return html if cv is not None and C.estado(cv).al_dia else marcar(html)


def _pdf(cv: Curriculum) -> tuple[Path, int]:
    destino = Path(settings.MEDIA_ROOT) / "trabajos" / f"{timezone.localdate():%Y/%m}" / f"curriculum-{cv.pk}-{timezone.now():%H%M%S}.pdf"
    destino.parent.mkdir(parents=True, exist_ok=True)
    if plantilla_word := ruta_word(cv.plantilla):
        try:
            lleno = word.llenar(plantilla_word, cv.datos, Path(cv.foto.path) if cv.foto else None,
                                destino.with_suffix(".docx"), ref=sello.ficha(cv.pk))
            hecho = word.a_pdf(lleno, destino.parent / f"{destino.stem}_pdf")
        except word.ErrorPlantilla as e:
            raise pdf.ErrorPDF(str(e)) from e
        hecho.replace(destino)
        import fitz

        sello.sellar(destino, cv.pk)
        registrar(destino, curriculum=cv)
        _copia_en_carpeta(cv, destino, ".pdf")
        with fitz.open(destino) as doc:
            return destino, doc.page_count
    foto = Path(cv.foto.path).as_uri() if cv.foto else ""
    paginas = pdf.html_a_pdf(render_hoja(cv.datos, cv.plantilla, foto_url=foto, para_pdf=True), destino)
    sello.sellar(destino, cv.pk)
    registrar(destino, curriculum=cv)
    _copia_en_carpeta(cv, destino, ".pdf")
    return destino, paginas


def _copia_en_carpeta(cv: Curriculum, archivo: Path, extension: str) -> None:
    """El último PDF o Word queda también en la carpeta del cliente, para abrirlo desde Windows."""
    import shutil

    if cv.carpeta:
        try:
            shutil.copyfile(archivo, cv.carpeta / f"Currículum - {almacen.nombre_valido(cv.cliente)}{extension}")
        except OSError:  # abierto en Word o en el visor de PDF: se queda la copia anterior
            pass


def _aviso_paginas(request, paginas):
    if paginas > 1:
        messages.warning(request, f"El currículum salió en {paginas} hojas. Acorta algún texto si debe caber en una.")


@require_POST
def enviar(request, pk, ya_guardado=False):
    cv = almacen.obtener_o_404(pk)
    if not ya_guardado:
        cv, error = _guardar(request, cv)
        if error:
            return _editor(request, cv, error)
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
        cv, error = _guardar(request, cv)
        if error:
            return _editor(request, cv, error)
    if bloqueo := _falta_cobro(request, cv):
        return bloqueo
    try:
        ruta, paginas = _pdf(cv)
    except pdf.ErrorPDF as e:
        messages.error(request, str(e))
        return redirect("curriculos:editar", cv.pk)
    return FileResponse(open(ruta, "rb"), as_attachment=True, filename=f"Currículum {cv.cliente}.pdf",
                        content_type="application/pdf")


# --- Audios y texto de WhatsApp ----------------------------------------------
def _panel_contexto(cv) -> dict:
    items = almacen.transcripciones(cv.pk)
    pendientes = [t for t in items if t.estado in ("pendiente", "procesando")]
    audios_ = [t for t in items if t.tipo == "audio"]
    for t in items:
        t.detectado = transcribir.detectar(t.texto) if t.estado == "listo" else None
    hechos = len([t for t in audios_ if t.estado in ("listo", "error")])
    return {"transcripciones": items, "items": items, "pendientes": pendientes,
            "progreso": f"Transcribiendo {hechos + 1} de {len(audios_)}…" if pendientes else ""}


def _ia_contexto(cv) -> dict:
    from ia import llenar
    from ia.models import ConfigIA

    estado = llenar.estado(cv.pk)
    esperando = bool(estado and estado.get("estado") in ("pendiente", "procesando"))
    secciones = llenar.secciones(cv.datos, estado["propuesta"]) if estado and estado.get("estado") == "listo" else []
    return {"config": ConfigIA.cargar(), "estado": estado, "esperando": esperando, "secciones": secciones,
            "hay_textos": bool(llenar.textos(cv.pk))}


def _panel_ia(request, cv):
    return render(request, "curriculos/_panel_ia.html", {"cv": cv, "ia": _ia_contexto(cv)})


def ia(request, pk):
    """«✨ Llenar con IA»: POST lo pide (lo procesa el vigilante); GET muestra cómo va."""
    from ia import llenar
    from ia.models import ConfigIA

    cv = almacen.obtener_o_404(pk)
    if request.method == "POST" and ConfigIA.cargar().lista and llenar.textos(cv.pk):
        llenar.pedir(cv.pk)
    return _panel_ia(request, cv)


@require_POST
def ia_descartar(request, pk):
    from ia import llenar

    cv = almacen.obtener_o_404(pk)
    llenar.descartar(cv.pk)
    return _panel_ia(request, cv)


@require_POST
def ia_aplicar(request, pk):
    """Guarda lo escrito en el formulario y le suma lo que el empleado escogió de la propuesta."""
    from ia import llenar

    cv = almacen.obtener_o_404(pk)
    cv, error = _guardar(request, cv)
    if error:
        return _editor(request, cv, error)
    estado = llenar.estado(cv.pk) or {}
    escogidas = set(request.POST.getlist("ia_seccion"))
    if estado.get("estado") == "listo" and escogidas:
        cv.datos = D.limpiar(llenar.a_post(llenar.combinar(cv.datos, estado.get("propuesta") or {}, escogidas)))
        cv.cliente = cv.datos["nombre"] or cv.cliente
        cv.telefono = cv.datos["telefono"]
        cv.save()
        messages.success(request, "Listo: se pasó al currículum lo que escogiste. Revísalo antes de imprimir.")
    llenar.descartar(cv.pk)
    return redirect("curriculos:editar", cv.pk)


def _panel(request, cv, errores=None):
    return render(request, "curriculos/_panel_audios.html", {"cv": cv, "errores": errores or [], **_panel_contexto(cv),
                                                             "parcial": True, "ia": _ia_contexto(cv)})


def _recibir(request, cv) -> list[str]:
    errores = []
    archivos = request.FILES.getlist("audios")[:10]
    for f in archivos:
        ext = Path(f.name).suffix.lower()
        if ext not in transcribir.EXTENSIONES:
            errores.append(f"«{f.name}» no es un audio que Printable pueda escuchar.")
            continue
        if f.size > transcribir.MAX_MB * 1024 * 1024:
            errores.append(f"«{f.name}» pesa más de {transcribir.MAX_MB} MB.")
            continue
        almacen.agregar_audio(cv, f, Path(f.name).name[:100])
    texto = (request.POST.get("texto") or "").strip()[:20000]
    if texto:
        almacen.agregar_texto(cv, texto)
    if archivos and len(errores) < len(archivos):
        transcribir.encolar()
    return errores


def audios(request, pk):
    cv = almacen.obtener_o_404(pk)
    errores = _recibir(request, cv) if request.method == "POST" else []
    if request.method == "GET" and any(t.estado in ("pendiente", "procesando") for t in almacen.transcripciones(cv.pk)):
        transcribir.encolar()  # por si Printable se reinició a mitad
    return _panel(request, cv, errores)


@require_POST
def audios_nuevo(request):
    cv, _error = _guardar(request, None)
    _recibir(request, cv)
    respuesta = HttpResponse(status=204)
    respuesta["HX-Redirect"] = reverse("curriculos:editar", args=[cv.pk])
    return respuesta


@require_POST
def audio_quitar(request, pk, t):
    cv = almacen.obtener_o_404(pk)
    if not almacen.quitar_transcripcion(cv, t):
        from django.http import Http404

        raise Http404("Ese audio ya no está.")
    return _panel(request, cv)


def foto(request, pk):
    cv = almacen.obtener_o_404(pk)
    if not cv.foto:
        from django.http import Http404

        raise Http404("Sin foto.")
    return FileResponse(open(cv.foto.path, "rb"))


def original(request, pk):
    """El archivo de antes de Printable (la copia marcada que quedó en su carpeta)."""
    doc = almacen.obtener_o_404(pk)
    if not doc.original:
        from django.http import Http404

        raise Http404("Este documento no tiene archivo original.")
    return FileResponse(open(doc.original, "rb"), as_attachment=True, filename=doc.original.name)


# --- Plantillas propias en Word -------------------------------------------------
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@require_POST
def descargar_word(request, pk):
    cv, error = _guardar(request, almacen.obtener_o_404(pk))
    plantilla_word = ruta_word(cv.plantilla)
    if error or not plantilla_word:
        messages.error(request, error or "Elige una plantilla de Word para descargar el Word lleno.")
        return redirect("curriculos:editar", cv.pk)
    if bloqueo := _falta_cobro(request, cv):
        return bloqueo
    destino = cv.carpeta / f"Currículum - {almacen.nombre_valido(cv.cliente)}.docx"
    try:
        word.llenar(plantilla_word, cv.datos, Path(cv.foto.path) if cv.foto else None, destino, ref=sello.ficha(cv.pk))
    except word.ErrorPlantilla as e:
        messages.error(request, str(e))
        return redirect("curriculos:editar", cv.pk)
    return FileResponse(open(destino, "rb"), as_attachment=True, filename=f"Currículum {cv.cliente}.docx", content_type=DOCX)


@solo_dueno
def plantillas(request):
    error = None
    if request.method == "POST":
        nombre = " ".join((request.POST.get("nombre") or "").split())[:60]
        archivo = request.FILES.get("archivo")
        if not nombre or not archivo:
            error = "Ponle un nombre y elige el archivo de Word (.docx)."
        elif not archivo.name.lower().endswith(".docx") or archivo.size > 15 * 1024 * 1024:
            error = "La plantilla debe ser un Word .docx de menos de 15 MB."
        else:
            p = PlantillaWord(nombre=nombre)
            p.archivo.save(f"plantilla-{timezone.now():%Y%m%d%H%M%S}.docx", archivo, save=False)
            try:
                malas = word.validar(Path(p.archivo.path))
            except word.ErrorPlantilla as e:
                malas, error = None, str(e)
            if malas:
                error = "Estas marcas no existen: " + ", ".join(f"«{m}»" for m in malas) + ". Revisa cómo están escritas."
            if error:
                p.archivo.delete(save=False)
            else:
                p.save()
                messages.success(request, f"Plantilla «{p.nombre}» agregada. Ya aparece en el editor de currículums.")
                return redirect("curriculos:plantillas")
    return render(request, "curriculos/plantillas.html", {
        "plantillas": PlantillaWord.objects.all(), "error": error, "marcas": MARCAS}, status=200)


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


def plantilla_ejemplo(request):
    import io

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
    return FileResponse(b, as_attachment=True, filename="Plantilla de ejemplo.docx", content_type=DOCX)


@solo_dueno
@require_POST
def plantilla_borrar(request, pk):
    p = get_object_or_404(PlantillaWord, pk=pk)
    for cv in almacen.todos():
        if cv.plantilla == p.clave:
            cv.plantilla = "clasica"
            cv.save(tocar=False)
    p.archivo.delete(save=False)
    p.delete()
    messages.info(request, f"Plantilla «{p.nombre}» borrada.")
    return redirect("curriculos:plantillas")


# --- Cobro del servicio ---------------------------------------------------------
def _falta_cobro(request, cv):
    e = C.estado(cv)
    if e.al_dia:
        if e.ultimo and e.ultimo.huella != C.huella(cv):
            CobroCurriculum.objects.filter(pk=e.ultimo.pk).update(huella=C.huella(cv))
        return None
    messages.error(request, f"Cobra el servicio antes de imprimir o descargar: RD$ {e.precio:,.2f}.")
    return redirect("curriculos:editar", cv.pk)


@require_POST
def cobrar(request, pk, ya_guardado=False):
    cv = almacen.obtener_o_404(pk)
    if not ya_guardado:
        cv, error = _guardar(request, cv)
        if error:
            return _editor(request, cv, error)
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


@solo_dueno
@require_POST
def anular_cobro(request, pk):
    c = get_object_or_404(CobroCurriculum, pk=pk)
    CobroCurriculum.objects.filter(pk=c.pk).update(anulada=True)
    messages.info(request, f"Cobro de RD$ {c.total:,.2f} anulado.")
    return redirect("curriculos:editar", c.curriculum_codigo) if c.curriculum_codigo else redirect("trabajos:historial")


@solo_dueno
def precios(request):
    cfg = ConfigCurriculos.cargar()
    if request.method == "POST":
        from decimal import Decimal, InvalidOperation

        try:
            hacer = Decimal(request.POST.get("precio_hacer") or "0")
            actualizar = Decimal(request.POST.get("precio_actualizar") or "0")
            if hacer < 0 or actualizar < 0 or hacer > 999999 or actualizar > 999999:
                raise InvalidOperation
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


def urls_de(cv: Curriculum) -> dict:
    return {n: reverse(f"curriculos:{n}", args=[cv.pk]) for n in ("editar", "enviar", "descargar", "descargar_word", "audios", "cobrar")}


@require_POST
def autoguardar(request):
    """Guardado automático del editor (sin la foto: esa se guarda con el botón)."""
    datos = D.limpiar(request.POST)
    cv = almacen.obtener(request.POST.get("cv"))
    if cv is None:
        if not datos["nombre"]:
            return JsonResponse({"pk": None})
        cv = Curriculum(usuario=request.user if request.user.is_authenticated else None)
    cv.datos, cv.plantilla = datos, _plantilla(request.POST)
    cv.cliente = datos["nombre"] or cv.cliente or "Sin nombre"
    cv.telefono = datos["telefono"]
    cv.save()
    return JsonResponse({"pk": cv.pk, "urls": urls_de(cv), "hora": timezone.localtime(cv.actualizado).strftime("%I:%M %p").lstrip("0")})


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
        cfg = ConfigCurriculos.cargar()
        precio = cfg.precio_hacer if r.tipo == "hacer" else cfg.precio_actualizar
        if precio <= 0:
            messages.error(request, "Falta poner el precio del servicio. Pídele al dueño que lo ponga en Currículums → Precios.")
            return redirect(url)
        cobro_ = CobroCurriculum.objects.create(curriculum_codigo=r.curriculum.pk if r.curriculum else "",
                                                documento=trabajo.nombre_original[:255], tipo=r.tipo,
                                                total=precio, usuario=usuario, telefono=r.telefono, correo=r.correo)
        HuellaDocumento.objects.create(huella=r.huella, cobro=cobro_)
        cambios.update(curriculum_estado="cobrado", curriculum_cobro=cobro_)
        messages.success(request, f"Servicio de currículum cobrado: RD$ {precio:,.2f}. Ya puedes imprimirlo.")
    Trabajo.objects.filter(pk=trabajo.pk).update(**cambios)
    return redirect(url)


@solo_dueno
def miniatura_trabajo(request, pk):
    import fitz

    from trabajos.models import Trabajo

    trabajo = get_object_or_404(Trabajo, pk=pk)
    try:
        with fitz.open(trabajo.ruta_normalizada) as doc:
            png = doc[0].get_pixmap(dpi=40).tobytes("png")
    except Exception:
        from django.http import Http404

        raise Http404("El archivo ya no está en la PC.")
    return HttpResponse(png, content_type="image/png")
