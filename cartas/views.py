from decimal import Decimal, InvalidOperation
import re
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.http import require_POST

from config.permisos import solo_dueno
from curriculos import pdf, sello, word
from trabajos import servicios
from trabajos.conversion import ArchivoNoValido

from . import cobro as C
from . import identificar as id_cartas
from . import render as R
from . import tipos as T
from . import almacen
from .almacen import Carta
from .models import CobroCarta, ConfigCartas, PlantillaCarta

ESPACIO = "carta"  # firma propia del sello: una carta nunca pasa por currículum


def _tipo(valor) -> str:
    return valor if valor in T.TIPOS else "trabajo"


def _plantillas(tipo: str) -> dict:
    return {"fabrica": "De fábrica", **{p.clave: p.nombre for p in PlantillaCarta.objects.filter(tipo=tipo)}}


def _plantilla(post, tipo: str) -> str:
    valor = post.get("plantilla", "fabrica")
    return valor if valor in _plantillas(tipo) else "fabrica"


def _ruta_plantilla(clave: str) -> Path | None:
    if clave.startswith("word-") and clave[5:].isdigit():
        p = PlantillaCarta.objects.filter(pk=clave[5:]).first()
        return Path(p.archivo.path) if p else None
    return None


def _nombre_archivo(c: Carta, extension: str) -> str:
    nombre = f"{T.TIPOS[c.tipo].nombre} - {c.persona or 'sin nombre'}"
    return "".join(ch for ch in nombre if ch not in '\\/:*?"<>|') + extension


def documentos(request):
    """Menú Documentos: currículums y cartas en un solo lugar."""
    from curriculos import almacen as almacen_cv
    from curriculos import cobro as cobro_cv
    from documentos.carpeta import raiz

    cvs, cartas = almacen_cv.todos(), almacen.todas()
    estados_cv, estados_cartas = cobro_cv.estados(cvs), C.estados(cartas)
    return render(request, "cartas/documentos.html", {
        "cvs_total": len(cvs), "cartas_total": len(cartas), "carpeta": raiz(),
        # los importados de antes de Printable no deben nada hasta que se cambien
        "cvs_falta": sum(1 for cv in cvs if not cv.importado and not estados_cv[cv.pk].al_dia),
        "cartas_falta": sum(1 for c in cartas if not c.importado and not estados_cartas[c.pk].al_dia),
    })


# --- lista ---------------------------------------------------------------------------------------------------------
def lista(request):
    q = request.GET.get("q", "").strip()[:60]
    cartas = almacen.todas()
    if q:
        cartas = [c for c in cartas if q.lower() in c.persona.lower() or q.lower() in c.empresa.lower()]
    cartas = cartas[:200]
    lote = C.estados(cartas)
    for c in cartas:
        c.estado_cobro = lote[c.pk]
    return render(request, "cartas/lista.html", {"cartas": cartas, "q": q})


# --- editor --------------------------------------------------------------------------------------------------------
def _guardar(request, c: Carta | None) -> Carta:
    tipo = c.tipo if c else _tipo(request.POST.get("tipo"))
    datos = T.limpiar(tipo, request.POST)
    if "fecha" in datos and not datos["fecha"]:  # la carta queda con la fecha del día en que se hizo
        datos["fecha"] = (c.datos.get("fecha") if c and c.datos.get("fecha") else timezone.localdate().isoformat())
    c = c or Carta(tipo=tipo, usuario=request.user if request.user.is_authenticated else None)
    c.datos, c.plantilla = datos, _plantilla(request.POST, tipo)
    c.persona = datos.get("nombre", "")[:80]
    c.empresa = datos.get("empresa", "")[:120]
    c.save()
    if datos.get("empresa") and "firmante" in datos:
        almacen.recordar_empresa(datos["empresa"], datos["firmante"], datos.get("cargo_firmante", ""), datos.get("ciudad", ""),
                                 rnc=datos.get("rnc", ""), telefono_empresa=datos.get("telefono_empresa", ""))
    if "logo_posicion" in datos:
        _logo(request, c)
    return c


def _logo(request, c: Carta) -> None:
    """Logo opcional de la empresa: subir, quitar o traer el que ya tiene la empresa."""
    import shutil

    from PIL import Image, UnidentifiedImageError

    destino = c.carpeta / "logo.png"
    if request.POST.get("quitar_logo"):
        destino.unlink(missing_ok=True)
    elif archivo := request.FILES.get("logo"):
        try:
            if archivo.size > 8 * 1024 * 1024:
                raise ValueError
            with Image.open(archivo) as im:
                im.load()
                im = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB")
                im.thumbnail((1200, 1200))
                im.save(destino, "PNG")
        except (UnidentifiedImageError, ValueError, OSError):
            messages.error(request, "El archivo del logo no es una imagen (usa JPG o PNG de menos de 8 MB).")
    elif request.POST.get("logo_empresa") and not destino.exists() and (de_empresa := almacen.logo_empresa(c.empresa)):
        shutil.copyfile(de_empresa, destino)
    if destino.exists() and c.empresa:
        almacen.guardar_logo_empresa(c.empresa, destino)


def _editor(request, c: Carta | None, tipo: str):
    datos = T.limpiar(tipo, request.POST) if request.method == "POST" else (c.datos if c else T.limpiar(tipo, {}))
    grupos = {}
    for campo in T.TIPOS[tipo].campos:
        grupos.setdefault(campo.grupo, []).append((campo, datos.get(campo.nombre, "")))
    return render(request, "cartas/editor.html", {
        "carta": c, "tipo": tipo, "tipo_info": T.TIPOS[tipo], "grupos": grupos, "plantillas": _plantillas(tipo),
        "plantilla": c.plantilla if c else "fabrica", "cobro": C.estado(c) if c else None,
        "precio": ConfigCartas.cargar().precio, "empresas": almacen.nombres_empresas(),
        "logo_url": f"{reverse('cartas:logo', args=[c.pk])}?v={int(c.logo.stat().st_mtime)}" if c and c.logo else "",
    })


def nueva(request):
    if request.method != "POST":
        tipo = request.GET.get("tipo")
        if tipo not in T.TIPOS:
            return render(request, "cartas/elegir.html", {"tipos": T.TIPOS})
        return _editor(request, None, tipo)
    c = _guardar(request, None)
    accion = request.POST.get("accion")
    if accion in ACCIONES:
        return ACCIONES[accion](request, c.pk, ya_guardado=True)
    messages.success(request, "Carta guardada.")
    return redirect("cartas:editar", c.pk)


def editar(request, pk):
    c = almacen.obtener_o_404(pk)
    if request.method != "POST":
        return _editor(request, c, c.tipo)
    _guardar(request, c)
    messages.success(request, "Carta guardada.")
    return redirect("cartas:editar", c.pk)


@require_POST
def vista(request):
    tipo = _tipo(request.POST.get("tipo"))
    datos = T.limpiar(tipo, request.POST)
    if ruta := _ruta_plantilla(_plantilla(request.POST, tipo)):
        try:
            html = word.vista_png(ruta, T.contexto(tipo, datos), None)
        except word.ErrorPlantilla as e:
            html = f'<p style="font:16px sans-serif;padding:2rem;color:#b3261e">{escape(str(e))}</p>'
        return HttpResponse(_con_marca(html, request), content_type="text/html; charset=utf-8")
    logo = request.POST.get("logo_url", "")
    if not re.match(r"^(blob:|/cartas/[0-9A-Z]{1,12}/logo/|/cartas/empresa-logo/\?)", logo):
        logo = ""
    return HttpResponse(_con_marca(R.html(T.bloques(tipo, datos, logo=logo or None)), request),
                        content_type="text/html; charset=utf-8")


def _con_marca(html: str, request) -> str:
    """Sin cobrar, la vista previa lleva la marca de agua: una captura no le sirve al cliente."""
    from documentos.marca import marcar

    c = almacen.obtener(request.POST.get("carta") or "")
    return html if c is not None and C.estado(c).al_dia else marcar(html)


def empresa(request):
    nombre = request.GET.get("nombre") or ""
    e = almacen.empresa(nombre)
    if not e:
        return JsonResponse({})
    datos = {k: e.get(k, "") for k in ("firmante", "cargo_firmante", "ciudad", "rnc", "telefono_empresa")}
    if logo := almacen.logo_empresa(nombre):
        datos["logo"] = f"{reverse('cartas:logo_empresa')}?{urlencode({'nombre': nombre, 'v': int(logo.stat().st_mtime)})}"
    return JsonResponse(datos)


def logo(request, pk):
    c = almacen.obtener_o_404(pk)
    if not c.logo:
        from django.http import Http404

        raise Http404("Sin logo.")
    return FileResponse(open(c.logo, "rb"), content_type="image/png")


def logo_empresa(request):
    ruta = almacen.logo_empresa(request.GET.get("nombre") or "")
    if not ruta:
        from django.http import Http404

        raise Http404("Sin logo.")
    return FileResponse(open(ruta, "rb"), content_type="image/png")


# --- cobro, impresión y Word ----------------------------------------------------------------------------------------
def _preparar(request, pk, ya_guardado):
    c = almacen.obtener_o_404(pk)
    if not ya_guardado and request.method == "POST" and request.POST.get("nombre") is not None:
        c = _guardar(request, c)
    if faltan := T.faltan(c.tipo, c.datos):
        messages.error(request, "Falta: " + ", ".join(faltan) + ".")
        return c, redirect("cartas:editar", c.pk)
    return c, None


def _falta_cobro(request, c: Carta):
    e = C.estado(c)
    if e.al_dia:
        if e.ultimo.huella != C.huella(c):
            CobroCarta.objects.filter(pk=e.ultimo.pk).update(huella=C.huella(c))
        return None
    messages.error(request, f"Cobra la carta antes de imprimir o descargar: RD$ {e.precio:,.2f}.")
    return redirect("cartas:editar", c.pk)


@require_POST
def cobrar(request, pk, ya_guardado=False):
    c, error = _preparar(request, pk, ya_guardado)
    if error:
        return error
    try:
        hecho = C.cobrar(c, request.user)
    except C.SinPrecio as e:
        messages.error(request, str(e))
        return redirect("cartas:editar", c.pk)
    if hecho:
        messages.success(request, f"Carta cobrada: RD$ {hecho.total:,.2f}. Ya puedes imprimirla o descargarla.")
    else:
        messages.info(request, "Esta carta ya está cobrada.")
    return redirect("cartas:editar", c.pk)


def _word(c: Carta, destino: Path) -> Path:
    if ruta := _ruta_plantilla(c.plantilla):
        return word.llenar(ruta, T.contexto(c.tipo, c.datos), None, destino, ref=sello.ficha(c.pk, ESPACIO))
    return R.word(T.bloques(c.tipo, c.datos, logo=c.logo), destino, ref=sello.ficha(c.pk, ESPACIO))


def _pdf(c: Carta) -> Path:
    destino = Path(settings.MEDIA_ROOT) / "trabajos" / f"{timezone.localdate():%Y/%m}" / f"carta-{c.pk}-{timezone.now():%H%M%S}.pdf"
    destino.parent.mkdir(parents=True, exist_ok=True)
    if _ruta_plantilla(c.plantilla):
        try:
            hecho = word.a_pdf(_word(c, destino.with_suffix(".docx")), destino.parent / f"{destino.stem}_pdf")
        except word.ErrorPlantilla as e:
            raise pdf.ErrorPDF(str(e)) from e
        hecho.replace(destino)
    else:
        pdf.html_a_pdf(R.html(T.bloques(c.tipo, c.datos, logo=c.logo), para_pdf=True), destino)
    sello.sellar(destino, c.pk, ESPACIO)
    id_cartas.registrar(destino, carta=c)
    _copia_en_carpeta(c, destino, ".pdf")
    return destino


def _copia_en_carpeta(c: Carta, archivo: Path, extension: str) -> None:
    import shutil

    if c.carpeta:
        try:
            shutil.copyfile(archivo, c.carpeta / f"{almacen.nombre_valido(c.titulo)}{extension}")
        except OSError:  # abierto en Word o en el visor de PDF: se queda la copia anterior
            pass


@require_POST
def enviar(request, pk, ya_guardado=False):
    c, error = _preparar(request, pk, ya_guardado)
    if error or (error := _falta_cobro(request, c)):
        return error
    try:
        ruta = _pdf(c)
        trabajo = servicios.crear_trabajo_desde(ruta, _nombre_archivo(c, ".pdf"), "subido")
    except (pdf.ErrorPDF, ArchivoNoValido) as e:
        messages.error(request, str(e))
        return redirect("cartas:editar", c.pk)
    return redirect(f"{reverse('trabajos:imprimir')}?trabajo={trabajo.pk}")


@require_POST
def descargar_word(request, pk, ya_guardado=False):
    c, error = _preparar(request, pk, ya_guardado)
    if error or (error := _falta_cobro(request, c)):
        return error
    destino = c.carpeta / f"{almacen.nombre_valido(c.titulo)}.docx"  # en la carpeta de la carta; se reemplaza
    try:
        _word(c, destino)
    except word.ErrorPlantilla as e:
        messages.error(request, str(e))
        return redirect("cartas:editar", c.pk)
    return FileResponse(open(destino, "rb"), as_attachment=True, filename=_nombre_archivo(c, ".docx"))


ACCIONES = {"cobrar": cobrar, "enviar": enviar, "word": descargar_word}


@require_POST
def decidir(request, pk):
    """Carta hecha fuera de Printable que llegó a Imprimir: se cobra (o el dueño la deja pasar)."""
    from trabajos.models import Trabajo

    trabajo = get_object_or_404(Trabajo, pk=pk)
    url = f"{reverse('trabajos:imprimir')}?trabajo={trabajo.pk}"
    opcion = request.POST.get("opcion")
    if trabajo.carta_estado != "pendiente" or opcion not in ("cobrar", "solo_imprimir"):
        return redirect(url)
    original = Path(trabajo.archivo.path) if trabajo.archivo else None
    if id_cartas.pagada(Path(trabajo.ruta_normalizada), original):
        Trabajo.objects.filter(pk=trabajo.pk).update(carta_estado="pagada")
        messages.info(request, "Esta carta ya está pagada. Ya puedes imprimirla.")
        return redirect(url)
    if opcion == "solo_imprimir":
        if not request.user.is_superuser:
            return redirect(url)
        Trabajo.objects.filter(pk=trabajo.pk).update(carta_estado="sin_cobro")
        messages.info(request, "Listo: se imprime sin cobrar la carta.")
        return redirect(url)
    precio = ConfigCartas.cargar().precio
    if precio <= 0:
        messages.error(request, "Falta poner el precio de las cartas. Pídele al dueño que lo ponga en Cartas → Precio.")
        return redirect(url)
    cobro_ = CobroCarta.objects.create(documento=trabajo.nombre_original[:255], total=precio,
                                       usuario=request.user if request.user.is_authenticated else None)
    id_cartas.registrar(Path(trabajo.ruta_normalizada), cobro=cobro_)
    Trabajo.objects.filter(pk=trabajo.pk).update(carta_estado="cobrada", carta_cobro=cobro_)
    messages.success(request, f"Carta cobrada: RD$ {precio:,.2f}. Ya puedes imprimirla.")
    return redirect(url)


def original(request, pk):
    """El archivo de antes de Printable (la copia marcada que quedó en su carpeta)."""
    doc = almacen.obtener_o_404(pk)
    if not doc.original:
        from django.http import Http404

        raise Http404("Este documento no tiene archivo original.")
    return FileResponse(open(doc.original, "rb"), as_attachment=True, filename=doc.original.name)


# --- solo el dueño --------------------------------------------------------------------------------------------------
@solo_dueno
@require_POST
def anular(request, pk):
    c = get_object_or_404(CobroCarta, pk=pk)
    CobroCarta.objects.filter(pk=c.pk).update(anulada=True)
    messages.info(request, f"Cobro de RD$ {c.total:,.2f} anulado.")
    return redirect("cartas:editar", c.carta_codigo) if c.carta_codigo else redirect("trabajos:historial")


@solo_dueno
def precio(request):
    cfg = ConfigCartas.cargar()
    if request.method == "POST":
        try:
            valor = Decimal(request.POST.get("precio") or "0")
            if not 0 <= valor <= 999999:
                raise InvalidOperation
        except InvalidOperation:
            messages.error(request, "Escribe un precio válido (un número de 0 en adelante).")
        else:
            cfg.precio = valor
            cfg.save()
            messages.success(request, "Precio de las cartas guardado.")
            return redirect("cartas:lista")
    return render(request, "cartas/precio.html", {"cfg": cfg})


CALCULADAS = [("{{ el_senor }}", "«el señor» o «la señora»"), ("{{ portador }}", "«portador» o «portadora»"),
              ("{{ salario_cifras }}", "RD$50,000.00"), ("{{ salario_letras }}", "cincuenta mil pesos dominicanos con 00/100"),
              ("{{ desde_texto }} / {{ hasta_texto }}", "enero de 2022"), ("{{ fecha_larga }}", "18 de diciembre de 2026"),
              ("{{ fecha_legal }}", "a los dieciocho (18) días del mes de diciembre del año dos mil veintiséis (2026)"),
              ("{{ titulo }}", "CARTA DE TRABAJO"),
              ("{%p for p in parrafos %}{{ p }}{%p endfor %}", "Los párrafos de la carta de fábrica")]


def _permitidas() -> set[str]:
    nombres = {c.nombre for t in T.TIPOS.values() for c in t.campos}
    return nombres | {"el_senor", "portador", "salario_cifras", "salario_letras", "desde_texto", "hasta_texto",
                      "fecha_larga", "fecha_legal", "titulo", "parrafos", "foto"}


@solo_dueno
def plantillas(request):
    error = None
    if request.method == "POST":
        tipo = request.POST.get("tipo")
        nombre = " ".join((request.POST.get("nombre") or "").split())[:60]
        archivo = request.FILES.get("archivo")
        if tipo not in T.TIPOS or not nombre or not archivo:
            error = "Elige el tipo de carta, ponle un nombre y elige el archivo de Word (.docx)."
        elif not archivo.name.lower().endswith(".docx") or archivo.size > 15 * 1024 * 1024:
            error = "La plantilla debe ser un Word .docx de menos de 15 MB."
        else:
            p = PlantillaCarta(tipo=tipo, nombre=nombre)
            p.archivo.save(f"carta-{timezone.now():%Y%m%d%H%M%S}.docx", archivo, save=False)
            try:
                malas = word.validar(Path(p.archivo.path), _permitidas())
            except word.ErrorPlantilla as e:
                malas, error = None, str(e)
            if malas:
                error = "Estas marcas no existen: " + ", ".join(f"«{m}»" for m in malas) + ". Revisa cómo están escritas."
            if error:
                p.archivo.delete(save=False)
            else:
                p.save()
                messages.success(request, f"Plantilla «{p.nombre}» agregada para {p.get_tipo_display().lower()}.")
                return redirect("cartas:plantillas")
    marcas = [(t.nombre, [(f"{{{{ {c.nombre} }}}}", c.etiqueta) for c in t.campos]) for t in T.TIPOS.values()]
    return render(request, "cartas/plantillas.html", {
        "plantillas": PlantillaCarta.objects.all(), "error": error, "tipos": T.TIPOS,
        "calculadas": CALCULADAS, "marcas": marcas})


@solo_dueno
@require_POST
def plantilla_borrar(request, pk):
    p = get_object_or_404(PlantillaCarta, pk=pk)
    for c in almacen.todas():
        if c.plantilla == p.clave:
            c.plantilla = "fabrica"
            c.save(tocar=False)
    p.archivo.delete(save=False)
    p.delete()
    messages.info(request, f"Plantilla «{p.nombre}» borrada.")
    return redirect("cartas:plantillas")
