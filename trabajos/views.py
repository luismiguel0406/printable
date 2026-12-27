from decimal import Decimal
import base64
import io
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from config import catalogo
from config.permisos import solo_dueno
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from impresora.models import Impresora
from perfiles.models import PerfilImpresion
from perfiles.sugerencia import sugerir

from . import servicios
from .conversion import ArchivoNoValido
from .forms import OpcionesForm, SubirForm
from .models import Bloqueo, Trabajo
from .resumen import resumen_del_dia
from .rangos import comprimir_rango, parsear_rango

MAX_PAGINAS_SELECTOR = 60  # más páginas: se usa el campo de texto


def _data_uri(img) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _guardar_subida(archivo) -> Trabajo:
    ext = Path(archivo.name).suffix.lower()
    if ext not in settings.EXTENSIONES_PERMITIDAS:
        raise ArchivoNoValido(f"Tipo de archivo no soportado: {ext or 'sin extensión'}")
    if archivo.size > settings.TAMANO_MAXIMO_ARCHIVO:
        raise ArchivoNoValido("El archivo es demasiado grande (máximo 50 MB)")
    temporal = Trabajo()
    temporal.archivo.save(archivo.name, archivo, save=False)
    try:
        return servicios.crear_trabajo_desde(Path(temporal.archivo.path), archivo.name, "subido")
    except ArchivoNoValido:
        temporal.archivo.delete(save=False)
        raise


def imprimir(request):
    subir = SubirForm()
    if request.method == "POST":
        subir = SubirForm(request.POST, request.FILES)
        if subir.is_valid():
            try:
                trabajo = _guardar_subida(subir.cleaned_data["archivo"])
            except ArchivoNoValido as e:
                subir.add_error("archivo", str(e))
            else:
                return redirect(f"{reverse('trabajos:imprimir')}?trabajo={trabajo.pk}")
    trabajo = None
    opciones = None
    if request.GET.get("trabajo", "").isdigit():
        trabajo = Trabajo.objects.filter(pk=request.GET["trabajo"]).first()
    sugerencia = None
    selector, selector_largo = [], False
    if trabajo and trabajo.estado != "impreso":
        impresora = trabajo.impresora
        if impresora is None:
            anterior = Trabajo.objects.filter(impresora__isnull=False).exclude(pk=trabajo.pk).order_by("-pk").first()
            impresora = anterior.impresora if anterior else None
        if impresora is not None and not Impresora.disponibles().filter(pk=impresora.pk).exists():
            impresora = None
        paginas = trabajo.paginas or list(range(1, trabajo.total_paginas + 1))
        sugerencia = sugerir(trabajo.paginas_color, paginas, impresora)
        manual = trabajo.perfil is not None and trabajo.perfil.impresora_id == getattr(
            sugerencia.impresora, "pk", None
        )
        opciones = OpcionesForm(
            impresora=sugerencia.impresora,
            initial={
                "impresora": sugerencia.impresora,
                "perfil": trabajo.perfil if manual else sugerencia.perfil,
                "perfil_manual": "1" if manual else "0",
                "copias": trabajo.copias,
                "escala": trabajo.escala,
                "paginas": comprimir_rango(trabajo.paginas)
                if trabajo.paginas and len(trabajo.paginas) < trabajo.total_paginas else "",
            },
        )
        if 1 < trabajo.total_paginas <= MAX_PAGINAS_SELECTOR:
            elegidas = set(trabajo.paginas or range(1, trabajo.total_paginas + 1))
            colores = trabajo.paginas_color
            try:
                urls = servicios.miniaturas_paginas(trabajo)
            except Exception:
                urls = []
            selector = [
                (n, url, colores[n - 1] if n <= len(colores) else None, n in elegidas)
                for n, url in enumerate(urls, start=1)
            ]
        elif trabajo.total_paginas > MAX_PAGINAS_SELECTOR:
            selector_largo = True
    return render(
        request,
        "trabajos/imprimir.html",
        {
            "subir": subir,
            "trabajo": trabajo,
            "opciones": opciones,
            "sugerencia": sugerencia,
            "selector": selector,
            "selector_largo": selector_largo,
            "hay_color_y_bn": len({c for _, _, c, _ in selector if c is not None}) == 2,
            "hay_perfiles": PerfilImpresion.objects.exists(),
            "hay_impresoras": Impresora.disponibles().exists(),
            "falta_printable": not Impresora.objects.filter(nombre_windows__iexact="Printable", activa=True).exists(),
        },
    )


@require_POST
def estimacion(request, pk):
    trabajo = get_object_or_404(Trabajo, pk=pk)
    form = OpcionesForm(request.POST)
    ctx = {"trabajo": trabajo, "error": None, "est": None, "perfiles": None}
    if trabajo.estado == "impreso":
        ctx["error"] = "Este trabajo ya se imprimió. Sube el archivo otra vez para reimprimir."
        return render(request, "trabajos/_estimacion.html", ctx)
    if not form.is_valid():
        ctx["error"] = catalogo.errores(form)
        return render(request, "trabajos/_estimacion.html", ctx)
    d = form.cleaned_data
    impresora, perfil = d["impresora"], d["perfil"]
    ctx["perfiles"] = PerfilImpresion.objects.filter(impresora=impresora)
    try:
        paginas = parsear_rango(d["paginas"], trabajo.total_paginas)
    except ValueError as e:
        ctx["error"] = str(e)
        return render(request, "trabajos/_estimacion.html", ctx)
    sugerencia = sugerir(trabajo.paginas_color, paginas, impresora)
    ctx["motivo"] = sugerencia.motivo
    if d["perfil_manual"] == "1" and perfil is not None:
        if perfil.impresora_id != impresora.pk:
            ctx["error"] = "El perfil no es de esta impresora. Elige uno de la lista."
            return render(request, "trabajos/_estimacion.html", ctx)
        ctx["manual"] = True
    else:
        perfil = sugerencia.perfil
    ctx["perfil"] = perfil
    if perfil is None:
        ctx["error"] = f"{impresora} no tiene perfiles. Crea uno en Perfiles."
        return render(request, "trabajos/_estimacion.html", ctx)
    try:
        est = servicios.estimar(
            servicios.documento_de(trabajo), perfil, paginas, d["copias"], d["escala"]
        )
    except ValueError as e:
        ctx["error"] = str(e)
    except KeyError as e:
        ctx["error"] = e.args[0]
    except Exception:  # archivo ilegible, sin memoria, etc.
        ctx["error"] = "No se pudo leer el archivo. Vuelve a subirlo."
    else:
        servicios.guardar_estimacion(trabajo, est, perfil, paginas, d["escala"])
        ctx["tarifas_en_cero"] = servicios.tarifas_en_cero(perfil)
        ctx["est"] = est
        colores = trabajo.paginas_color
        ctx["miniaturas"] = [
            (det, _data_uri(det.miniatura),
             colores[det.numero - 1] if det.numero <= len(colores) else None)
            for det in est.detalles
        ]
    if trabajo.curriculum_estado == "pendiente":
        from curriculos.models import ConfigCurriculos

        ctx["config_cv"] = ConfigCurriculos.cargar()
    if trabajo.carta_estado == "pendiente":
        from cartas.models import ConfigCartas

        ctx["precio_carta"] = ConfigCartas.cargar().precio
    return render(request, "trabajos/_estimacion.html", ctx)


@require_POST
def confirmar(request, pk):
    trabajo = get_object_or_404(Trabajo, pk=pk)
    url = f"{reverse('trabajos:imprimir')}?trabajo={trabajo.pk}"
    if trabajo.estado == "impreso":
        messages.info(request, "Este trabajo ya se imprimió. Sube el archivo otra vez para reimprimir.")
        return redirect(url)
    if not trabajo.paginas or trabajo.perfil_id is None:
        messages.error(request, "Primero calcula el precio con un perfil.")
        return redirect(url)
    if request.POST.get("huella") != trabajo.huella():
        messages.error(request, "Las opciones o el precio cambiaron. Revisa el precio antes de imprimir.")
        return redirect(url)
    if trabajo.curriculum_estado == "pendiente":
        messages.error(request, "Antes de imprimir, responde la pregunta del panel de la derecha.")
        return redirect(url)
    if trabajo.carta_estado == "pendiente":
        messages.error(request, "Antes de imprimir, cobra el servicio en el panel de la derecha.")
        return redirect(url)
    try:
        resultado = servicios.imprimir_trabajo(trabajo)
    except ValueError as e:
        messages.error(request, str(e))
        return redirect(url)
    if resultado.estado == "impreso":
        messages.info(request, f"Enviado a la impresora: {trabajo.nombre_original} — RD$ {trabajo.total}")
        return redirect("trabajos:imprimir")
    messages.error(request, f"No se pudo imprimir: {resultado.mensaje_error}")
    return redirect(url)


def _auditoria() -> dict:
    from django.db.models import Sum
    from django.utils import timezone

    from auditoria.models import ImpresionFuera, PeriodoSinVigilancia

    hoy = timezone.localdate()
    return {
        "periodos": PeriodoSinVigilancia.objects.all()[:50],
        "fuera": ImpresionFuera.objects.all()[:100],
        "paginas_fuera_hoy": ImpresionFuera.objects.filter(fecha__date=hoy).aggregate(s=Sum("paginas"))["s"] or 0,
        "hay_sin_revisar": PeriodoSinVigilancia.objects.filter(revisado=False).exists()
                           or ImpresionFuera.objects.filter(revisado=False).exists(),
    }


def _alquileres() -> list:
    """Últimos alquileres de consolas con sus jugadores y el tiempo legible."""
    from consolas.models import Alquiler
    from consolas.servicios import en_pausa, jugadores_de
    from cuadre.correo import horas

    qs = Alquiler.objects.select_related("consola", "cliente", "usuario").prefetch_related("jugadores")[:200]
    return [{"a": a, "tiempo": horas(a.minutos), "gratis": horas(a.minutos_gratis) if a.minutos_gratis else "", "pausa": en_pausa(a),
             "jugadores": ", ".join(j.nombre for j in jugadores_de(a))} for a in qs]


def _monedas(request) -> dict:
    """Recargas de juegos con costo y ganancia: solo las ve el dueño."""
    if not request.user.is_superuser:
        return {}
    from monedas.models import VentaMoneda

    recargas = list(VentaMoneda.objects.select_related("usuario")[:200])
    validas = [v for v in recargas if not v.anulada]
    from trabajos.models import Trabajo

    traidos = Trabajo.objects.filter(curriculum_estado="trajo").select_related("curriculum_por").order_by("-curriculum_cuando")[:100]
    return {"cv_traidos": traidos, "recargas": recargas, "recargas_total": sum((v.total for v in validas), Decimal("0")),
            "recargas_ganancia": sum((v.ganancia for v in validas), Decimal("0"))}


def historial(request):
    return render(
        request,
        "trabajos/historial.html",
        {"trabajos": Trabajo.objects.all()[:200], "bloqueos": Bloqueo.objects.filter(tipo="bloqueo")[:100],
         "resumen": resumen_del_dia(), **_auditoria(), **_monedas(request), "alquileres": _alquileres(),
         "cobros_cartas": _cobros_cartas(request)},
    )


def _cobros_cartas(request):
    if not request.user.is_superuser:
        return []
    from cartas.models import CobroCarta

    return CobroCarta.objects.select_related("usuario")[:100]


def bandeja(request):
    from django.utils import timezone

    desde = timezone.now() - timezone.timedelta(days=1)
    recibidos = Trabajo.objects.filter(origen="capturado", estado="estimado", creado__gte=desde)
    return render(
        request,
        "trabajos/_bandeja.html",
        {"recibidos": recibidos[:20], "bloqueos": Bloqueo.objects.filter(visto=False)[:10]},
    )


@require_POST
def quitar(request, pk):
    from urllib.parse import parse_qs, urlparse

    Trabajo.objects.filter(pk=pk, estado="estimado").update(estado="descartado")
    if not request.headers.get("HX-Request"):  # botón «Quitar» de la pantalla Imprimir
        return redirect("/")
    respuesta = bandeja(request)
    # Si se quitó el trabajo que está abierto en Imprimir, la pantalla se limpia.
    abierto = parse_qs(urlparse(request.headers.get("HX-Current-URL", "")).query).get("trabajo", [""])[0]
    if abierto == str(pk):
        respuesta["HX-Redirect"] = "/"
    return respuesta


@require_POST
def bloqueo_visto(request, pk):
    Bloqueo.objects.filter(pk=pk).update(visto=True)
    return bandeja(request)


@solo_dueno
def por_dia(request):
    """Lo vendido agrupado por día: últimos 31 días o el mes elegido."""
    from datetime import date, timedelta

    from django.utils import timezone as tz

    from .resumen import Resumen, resumen_por_dia

    hoy = tz.localdate()
    mes = request.GET.get("mes", "")
    try:
        anio, m = (int(x) for x in mes.split("-"))
        desde = date(anio, m, 1)
        hasta = (desde.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        titulo = desde
    except ValueError:
        desde, hasta, titulo, mes = hoy - timedelta(days=30), hoy, None, ""
    dias = resumen_por_dia(desde, hasta)
    suma = Resumen(*(sum((getattr(r, k) for _, r in dias), Decimal("0"))
                     for k in ("impresiones", "copias", "papeleria", "consolas", "monedas", "curriculos", "cartas")))
    meses = []
    d = hoy.replace(day=1)
    for _ in range(12):
        meses.append(d)
        d = (d - timedelta(days=1)).replace(day=1)
    from cuadre.grafico import RANGOS, series

    try:
        rango = int(request.GET.get("rango", 30))
    except ValueError:
        rango = 30
    grafico = series(hoy, rango)
    return render(request, "trabajos/por_dia.html",
                  {"dias": dias, "suma": suma, "mes": mes, "titulo": titulo, "meses": meses,
                   "grafico": grafico, "rango": rango if rango in RANGOS else 30, "rangos": RANGOS.items()})
