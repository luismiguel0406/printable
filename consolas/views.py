from datetime import datetime
from datetime import timezone as dt_timezone

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from config.permisos import solo_dueno

from . import fidelidad, logros, muro, servicios
from .models import Alquiler, Cliente, Consola, Logro, LogroDado, LogroMuro

OPCIONES = [(30, "30 min"), (60, "1 h"), (120, "2 h")]


class ConsolaForm(forms.ModelForm):
    precio_hora = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2, label="Precio por hora (RD$)")
    precio_media_hora = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2, label="Precio por media hora (RD$)")
    extra_control_hora = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2, initial=0, required=False,
                                            label="Control extra por hora (RD$, desde el 3.º control)")
    extra_control_media_hora = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2, initial=0, required=False,
                                                  label="Control extra por media hora (RD$)")

    def clean_extra_control_hora(self):
        return self.cleaned_data.get("extra_control_hora") or 0

    def clean_extra_control_media_hora(self):
        return self.cleaned_data.get("extra_control_media_hora") or 0

    class Meta:
        model = Consola
        fields = ["nombre", "imagen", "precio_hora", "precio_media_hora", "extra_control_hora", "extra_control_media_hora"]


def _tarjetas():
    tarjetas = []
    for c in Consola.objects.filter(activa=True):
        alquiler = c.alquiler_activo()
        tarjetas.append({
            "consola": c,
            "alquiler": alquiler,
            "xp": _xp(alquiler.cliente) if alquiler and alquiler.cliente else None,
            "jugadores": servicios.jugadores_de(alquiler) if alquiler else [],
            "opciones": [(m, texto, servicios.precio_por_minutos(c, m)) for m, texto in OPCIONES],
        })
    return tarjetas


def _progreso(cliente) -> str:
    """«3 de 5 h» (con medias horas: «4 ½ de 5 h»)."""
    horas, resto = divmod(cliente.minutos, 60)
    texto = f"{horas}{' ½' if resto >= 30 else ''}" if horas or resto < 30 else "½"
    return f"{texto} de {fidelidad.meta(cliente.plan) // 60} h"


def _sin_cliente_hoy():
    hoy = timezone.localdate()
    return [a for a in Alquiler.objects.filter(estado="terminado", cliente__isnull=True, minutos__gt=0).select_related("consola")
            if timezone.localdate(a.terminado_en) == hoy]


def lista(request):
    gratis = None
    if request.GET.get("evento") == "gratis":
        gratis = Cliente.objects.filter(pk=request.GET.get("cliente")).first()
    return render(request, "consolas/lista.html", {
        "tarjetas": _tarjetas(), "logros_muro": LogroMuro.objects.filter(activo=True),
        "avisos_black": Cliente.objects.filter(aviso_black=True),
        "sin_cliente": _sin_cliente_hoy(), "cliente_gratis": gratis,
        "nombres_clientes": Cliente.objects.values_list("nombre", flat=True),
        "logros_nuevos": [{**e, "svg": render_to_string("consolas/_icono_logro.html", {"icono": e["icono"]})}
                          for e in request.session.pop("logros", [])],
    })


def tarjetas(request):
    return render(request, "consolas/_tarjetas.html", {"tarjetas": _tarjetas(), "logros_muro": LogroMuro.objects.filter(activo=True)})


def _cliente_del_formulario(request):
    """Cliente elegido o escrito (por nombre, o teléfono si tiene). None si no pusieron ninguno.
    Lanza FaltaNombre si no se puede saber quién es."""
    try:
        cliente, nuevo = fidelidad.resolver(
            request.POST.get("cliente_id"), request.POST.get("cliente", ""), request.POST.get("telefono", "")
        )
    except fidelidad.VariosClientes as e:
        raise fidelidad.FaltaNombre(str(e)) from e
    except Cliente.DoesNotExist as e:
        raise fidelidad.FaltaNombre("Ese cliente ya no existe. Búscalo de nuevo.") from e
    if nuevo:
        quien = _quien_lo_trajo(request.POST.get("trajo", ""), cliente)
        if quien:
            cliente.referido_por = quien
            cliente.save(update_fields=["referido_por"])
        messages.info(request, f"Cliente nuevo: {cliente} (Club 5+1)." + (f" Lo trajo {quien}." if quien else ""))
    return cliente


def _jugadores_del_formulario(request) -> list:
    """Los otros jugadores con nombre (se registran si son nuevos). FaltaNombre si un nombre es ambiguo."""
    jugadores = []
    for nombre in request.POST.getlist("jugadores"):
        try:
            c, _ = fidelidad.resolver(None, nombre)
        except fidelidad.VariosClientes as e:
            raise fidelidad.FaltaNombre(str(e)) from e
        if c:
            jugadores.append(c)
    return jugadores


def _quien_lo_trajo(texto: str, nuevo):
    texto = (texto or "").strip()
    if not texto:
        return None
    if fidelidad.es_telefono(texto):
        quien = fidelidad.buscar(texto)
    else:
        iguales = list(Cliente.objects.filter(nombre__iexact=texto).exclude(pk=nuevo.pk)[:2])
        quien = iguales[0] if len(iguales) == 1 else None
    return quien if quien and quien.pk != nuevo.pk else None


def _celebrar(request, alquiler):
    nuevos = getattr(alquiler, "logros_nuevos", None)
    if nuevos:
        request.session["logros"] = request.session.get("logros", []) + nuevos


@require_POST
def iniciar(request, pk):
    consola = get_object_or_404(Consola, pk=pk, activa=True)
    premio = request.POST.get("premio") == "1"
    regalo = request.POST.get("regalo") == "1" and not premio
    minutos = servicios.minutos_validos(request.POST.get("minutos") or (60 if premio else 30 if regalo else None))
    try:
        cliente = _cliente_del_formulario(request)
    except fidelidad.FaltaNombre as e:
        messages.error(request, str(e))
        return redirect("consolas:lista")
    try:
        jugadores = _jugadores_del_formulario(request) if cliente else []
    except fidelidad.FaltaNombre as e:
        messages.error(request, str(e))
        return redirect("consolas:lista")
    controles = servicios.controles_validos(request.POST.get("controles"))
    if minutos is None:
        messages.error(request, "Elige un tiempo en bloques de 30 minutos (máximo 12 horas).")
    else:
        try:
            alquiler = servicios.iniciar(consola, minutos, request.user, cliente=cliente, premio=premio, regalo=regalo,
                                         controles=controles, jugadores=jugadores)
        except fidelidad.SinHoraGratis as e:
            messages.error(request, str(e))
            return redirect("consolas:lista")
        if alquiler is None:
            messages.error(request, f"{consola} ya está en uso.")
        else:
            if alquiler.premio:
                que = "hora gratis" if premio else f"{alquiler.minutos_gratis} min gratis"
                messages.info(request, f"{consola}: {que} de {cliente} (RD$ 0).")
            else:
                messages.info(request, f"{consola}: {alquiler.minutos} min, RD$ {alquiler.total:,.2f}")
            # El navegador muestra «READY? GO!» en esa tarjeta.
            return redirect(f"{reverse('consolas:lista')}?evento=inicio&alquiler={alquiler.pk}")
    return redirect("consolas:lista")


@require_POST
def extender(request, pk):
    alquiler = get_object_or_404(Alquiler, pk=pk, estado="activo")
    minutos = servicios.minutos_validos(request.POST.get("minutos"))
    if minutos is None:
        messages.error(request, "Elige un tiempo en bloques de 30 minutos.")
    else:
        antes = alquiler.total
        servicios.extender(alquiler, minutos)
        messages.info(request, f"{alquiler.consola}: +{minutos} min, cobra RD$ {alquiler.total - antes:,.2f} más")
        return redirect(f"{reverse('consolas:lista')}?evento=extender&alquiler={alquiler.pk}&minutos={minutos}")
    return redirect("consolas:lista")


@require_POST
def restar(request, pk):
    alquiler = get_object_or_404(Alquiler, pk=pk, estado="activo")
    minutos = servicios.minutos_validos(request.POST.get("minutos"))
    if minutos is None:
        messages.error(request, "Elige un tiempo en bloques de 30 minutos.")
    else:
        antes = alquiler.total
        if not servicios.restar(alquiler, minutos):
            messages.error(request, f"{alquiler.consola}: el alquiler debe quedar con al menos 30 minutos. Si ya no juegan, usa Terminar.")
        else:
            messages.info(request, f"{alquiler.consola}: −{minutos} min, devuelve RD$ {antes - alquiler.total:,.2f}")
            return redirect(f"{reverse('consolas:lista')}?evento=restar&alquiler={alquiler.pk}&minutos={minutos}")
    return redirect("consolas:lista")


@require_POST
def terminar(request, pk):
    alquiler = get_object_or_404(Alquiler, pk=pk, estado="activo")
    antes_de_tiempo = timezone.now() < alquiler.fin
    completadas = servicios.terminar(alquiler)
    _celebrar(request, alquiler)
    if alquiler.minutos == 0:
        messages.info(request, f"{alquiler.consola} quedó libre. Terminó en los primeros 2 minutos: no se cobra.")
    else:
        messages.info(request, f"{alquiler.consola} quedó libre. Se cobran {alquiler.minutos} min: RD$ {alquiler.total:,.2f}")
    _mensaje_tarjeta(request, alquiler)
    if completadas:
        extra = f"&consola={alquiler.consola_id}" + ("&fin=1" if antes_de_tiempo else "")
        return redirect(f"{reverse('consolas:lista')}?evento=gratis&cliente={alquiler.cliente_id}{extra}")
    if not antes_de_tiempo:
        return redirect("consolas:lista")  # el «GAME OVER» ya salió cuando se acabó el tiempo
    # Terminada antes de tiempo: el navegador muestra el «GAME OVER».
    return redirect(f"{reverse('consolas:lista')}?evento=terminar&consola={alquiler.consola_id}")


def _horas(minutos: int) -> str:
    horas, resto = divmod(minutos, 60)
    return f"{horas} h{' 30 min' if resto else ''}" if horas else f"{resto} min"


def _mensaje_tarjeta(request, alquiler):
    if alquiler.cliente is None or not alquiler.acreditado:
        return
    jugadores = servicios.jugadores_de(alquiler)
    partes = []
    for c in jugadores:
        c.refresh_from_db()
        texto = f"{c}: +{_horas(alquiler.acreditado)} ({_progreso(c)})"
        if c.gratis:
            texto += f" · {c.gratis} hora{'s' if c.gratis > 1 else ''} gratis"
        partes.append(texto)
    prefijo = f"Tiempo repartido entre {len(jugadores)}: " if len(jugadores) > 1 else ""
    messages.info(request, prefijo + " · ".join(partes))


def ficha(request):
    """Lo que se ve al escribir el nombre (o teléfono) del cliente: la lista para elegir, o su tarjeta."""
    cliente = Cliente.objects.filter(pk=request.GET.get("cliente_id") or None).first()
    q = (request.GET.get("q") or request.GET.get("cliente") or "").strip()
    return render(request, "consolas/_ficha.html", {
        "cliente": cliente, "q": q, "premio": request.GET.get("modo") != "asignar", "modo": request.GET.get("modo", "iniciar"),
        "opciones": [] if cliente else list(fidelidad.coincidencias(q)),
        "exacto": bool(q) and not fidelidad.es_telefono(q) and Cliente.objects.filter(nombre__iexact=q).exists(),
        "es_telefono": fidelidad.es_telefono(q),
        "progreso": _progreso(cliente) if cliente else "",
        "casillas": _casillas(cliente) if cliente else [],
        "xp": _xp(cliente) if cliente else None,
        "regalo": logros.PREMIO_MIN if cliente and cliente.regalo_min >= logros.PREMIO_MIN else 0,
        "todos": Cliente.objects.only("nombre") if not cliente else [],
    })


def _xp(cliente) -> dict:
    """Barra de progreso «gamer» hacia la próxima hora gratis."""
    meta = fidelidad.meta(cliente.plan)
    faltan = meta - cliente.minutos
    horas, resto = divmod(faltan, 60)
    texto_faltan = (f"{horas} h" if horas else "") + (" " if horas and resto else "") + (f"{resto} min" if resto else "")
    return {
        "pct": round(cliente.minutos * 100 / meta),
        "faltan": texto_faltan,
        "bloques": _casillas(cliente),
        "nivel": "BLACK" if cliente.plan == "black" else "CLUB",
        "racha": logros.racha(cliente),
    }


def _casillas(cliente):
    """Casillas de la tarjeta: True llena, «media» medio llena, False vacía."""
    llenas, resto = divmod(cliente.minutos, 60)
    total = fidelidad.meta(cliente.plan) // 60
    return [True] * llenas + (["media"] if resto else []) + [False] * (total - llenas - (1 if resto else 0))


@require_POST
def asignar(request, pk):
    alquiler = get_object_or_404(Alquiler, pk=pk)
    try:
        cliente = _cliente_del_formulario(request)
    except fidelidad.FaltaNombre as e:
        messages.error(request, str(e))
        return redirect("consolas:lista")
    if cliente is None:
        messages.error(request, "Escribe el teléfono del cliente.")
        return redirect("consolas:lista")
    completadas = servicios.asignar(alquiler, cliente)
    if completadas is None:
        messages.error(request, "Ese alquiler ya tiene cliente o es de otro día.")
        return redirect("consolas:lista")
    _celebrar(request, alquiler)
    alquiler.refresh_from_db()
    cliente.refresh_from_db()
    if alquiler.estado == "activo":
        messages.info(request, f"{alquiler.consola}: ahora es de {cliente}. Sus horas se suman al terminar.")
    else:
        _mensaje_tarjeta(request, alquiler)
    if completadas:
        return redirect(f"{reverse('consolas:lista')}?evento=gratis&cliente={cliente.pk}")
    return redirect("consolas:lista")


@require_POST
def entregada(request, pk):
    Cliente.objects.filter(pk=pk).update(aviso_black=False)
    return redirect("consolas:lista")


class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ["nombre", "telefono", "plan", "minutos", "gratis", "regalo_min"]
        labels = {"telefono": "Teléfono (opcional)", "minutos": "Minutos en la tarjeta actual",
                  "regalo_min": "Minutos gratis de logros"}

    def clean_telefono(self):
        tel = fidelidad.normalizar_telefono(self.cleaned_data["telefono"])
        if tel and len(tel) < 7:
            raise forms.ValidationError("Teléfono incompleto.")
        return tel


def clientes(request):
    q = request.GET.get("q", "").strip()
    lista_ = Cliente.objects.all()
    if q:
        digitos = fidelidad.normalizar_telefono(q)
        filtro = Q(nombre__icontains=q)
        if digitos:
            filtro |= Q(telefono__contains=digitos)
        lista_ = lista_.filter(filtro)
    filas = [(c, _xp(c)) for c in lista_.prefetch_related("logros")[:200]]
    return render(request, "consolas/clientes.html", {"filas": filas, "q": q})


def cliente(request, pk):
    """Ficha del cliente: tarjeta, racha, vitrina de logros, amigos que trajo e historial."""
    c = get_object_or_404(Cliente, pk=pk)
    vitrina = logros.vitrina(c)
    return render(request, "consolas/cliente.html", {
        "cliente": c, "xp": _xp(c), "vitrina": vitrina,
        "ganados": sum(1 for v in vitrina if v["ganado"]), "total_logros": len(vitrina),
        "reclutas": c.reclutas.all(), "historial": c.alquileres.select_related("consola")[:30],
        "horas": logros.horas_jugadas(c),
    })


@solo_dueno
def cliente_editar(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    form = ClienteForm(request.POST or None, instance=cliente)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.info(request, f"Cliente «{cliente}» guardado.")
        return redirect("consolas:cliente", pk=cliente.pk)
    return render(request, "consolas/cliente_editar.html", {"form": form, "cliente": cliente})


@solo_dueno
@require_POST
def cancelar(request, pk):
    alquiler = get_object_or_404(Alquiler, pk=pk)
    servicios.terminar(alquiler, "cancelado")
    messages.info(request, f"Alquiler de {alquiler.consola} cancelado: no cuenta en la caja.")
    return redirect("consolas:lista")


@solo_dueno
def administrar(request):
    form = ConsolaForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.info(request, f"Consola «{form.instance}» agregada.")
        return redirect("consolas:administrar")
    return render(request, "consolas/administrar.html", {
        "form": form, "consolas": Consola.objects.all(),
        "formularios": [(c, ConsolaForm(instance=c, prefix=f"c{c.pk}")) for c in Consola.objects.all()],
    })


@solo_dueno
@require_POST
def editar(request, pk):
    consola = get_object_or_404(Consola, pk=pk)
    prefijo = f"c{pk}" if f"c{pk}-nombre" in request.POST else None
    form = ConsolaForm(request.POST, request.FILES, instance=consola, prefix=prefijo)
    if form.is_valid():
        form.save()
        messages.info(request, f"Consola «{consola}» guardada.")
    else:
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
    return redirect("consolas:administrar")


@solo_dueno
@require_POST
def activa(request, pk):
    consola = get_object_or_404(Consola, pk=pk)
    consola.activa = not consola.activa
    consola.save(update_fields=["activa"])
    return redirect("consolas:administrar")


@require_POST
def controles(request, pk):
    alquiler = get_object_or_404(Alquiler, pk=pk, estado="activo")
    antes = alquiler.total
    servicios.cambiar_controles(alquiler, request.POST.get("controles"))
    messages.info(request, f"{alquiler.consola}: {alquiler.controles} control{'es' if alquiler.controles > 1 else ''}. "
                           f"Total RD$ {alquiler.total:,.2f}" + (f" (antes RD$ {antes:,.2f})" if antes != alquiler.total else ""))
    return redirect("consolas:lista")


@require_POST
def dar_logro(request, pk):
    alquiler = get_object_or_404(Alquiler, pk=pk)
    logro = get_object_or_404(LogroMuro, pk=request.POST.get("logro"), activo=True)
    jugador = next((j for j in servicios.jugadores_de(alquiler) if str(j.pk) == request.POST.get("jugador")), None)
    companeros = []
    try:
        if logro.equipo:
            for nombre in request.POST.getlist("companeros"):
                c, _ = fidelidad.resolver(None, nombre)
                if c:
                    companeros.append(c)
        eventos = muro.dar(logro, alquiler, companeros, request.user, jugador=jugador)
    except (muro.YaLoTiene, muro.SinCliente, fidelidad.FaltaNombre, fidelidad.VariosClientes) as e:
        messages.error(request, str(e))
        return redirect("consolas:lista")
    request.session["logros"] = request.session.get("logros", []) + eventos
    messages.info(request, f"«{logro}» para {', '.join(e['cliente'] for e in eventos)}: {logro.premio_texto}.")
    return redirect("consolas:lista")


@solo_dueno
@require_POST
def anular_logro(request, pk):
    dado = get_object_or_404(LogroDado, pk=pk)
    muro.anular(dado, request.user)
    messages.info(request, f"Anulado «{dado.logro}» de {dado.cliente}: se le quitó el premio.")
    return redirect("consolas:muro_admin")


class LogroMuroForm(forms.ModelForm):
    class Meta:
        model = LogroMuro
        fields = ["nombre", "juego", "mision", "premio_tipo", "premio_minutos", "equipo", "activo", "orden"]
        widgets = {"mision": forms.Textarea(attrs={"rows": 2})}


@solo_dueno
def muro_admin(request):
    return render(request, "consolas/muro_admin.html", {
        "catalogo": LogroMuro.objects.all(), "dados": muro.dados_hoy(),
    })


@solo_dueno
def muro_logro(request, pk=None):
    logro = get_object_or_404(LogroMuro, pk=pk) if pk else None
    form = LogroMuroForm(request.POST or None, instance=logro)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.info(request, f"Logro «{form.instance}» guardado.")
        return redirect("consolas:muro_admin")
    return render(request, "consolas/muro_logro.html", {"form": form, "logro": logro})


def muro_pantalla(request):
    """Para la TV del local: misiones, últimos logros y líderes del mes."""
    ultimos = LogroDado.objects.filter(anulado=False).select_related("logro", "cliente")[:8]
    return render(request, "consolas/muro.html", {
        "catalogo": LogroMuro.objects.filter(activo=True), "ultimos": ultimos,
        "lideres": muro.lideres_del_mes(), "automaticos": logros.para_el_muro(),
    })


# --- Muro en la TV -----------------------------------------------------------------------------
# Se ve sin iniciar sesión: Printable solo atiende a esta PC (127.0.0.1) y el muro solo muestra
# nombres y logros (nada de dinero ni botones). Así la TV no se sale cuando vence una sesión.

def _evento_tv(cliente, titulo, texto, icono, fecha):
    return {"cliente": cliente, "titulo": titulo, "texto": texto, "icono": icono, "t": fecha.timestamp(),
            "svg": render_to_string("consolas/_icono_logro.html", {"icono": icono})}


@login_not_required
def muro_tv(request):
    ultimos = LogroDado.objects.filter(anulado=False).select_related("logro", "cliente")[:6]
    return render(request, "consolas/muro_tv.html", {
        "catalogo": LogroMuro.objects.filter(activo=True), "ultimos": ultimos,
        "lideres": muro.lideres_del_mes(), "automaticos": logros.para_el_muro(),
        "ahora": timezone.now().timestamp(),
    })


@login_not_required
def muro_tv_nuevos(request):
    """Logros ganados desde `desde` (segundos), para anunciarlos en grande en la TV."""
    try:
        desde = datetime.fromtimestamp(float(request.GET.get("desde", "")), tz=dt_timezone.utc)
    except (TypeError, ValueError, OverflowError):
        desde = timezone.now()
    ahora = timezone.now()
    eventos = [
        _evento_tv(d.cliente.nombre, d.logro.nombre, d.logro.premio_texto.replace(" para cada uno", ""), "trofeo", d.fecha)
        for d in LogroDado.objects.filter(anulado=False, fecha__gt=desde, fecha__lte=ahora).select_related("logro", "cliente")
    ]
    for l in Logro.objects.filter(fecha__gt=desde, fecha__lte=ahora).select_related("cliente"):
        i = logros.info(l.codigo)
        eventos.append(_evento_tv(l.cliente.nombre, i.titulo, f"{i.premio} min gratis" if i.premio else "¡Nueva insignia!", i.icono, l.fecha))
    eventos.sort(key=lambda e: e["t"])
    return JsonResponse({"eventos": eventos[:12], "ahora": ahora.timestamp()})
