"""El Muro: administrarlo, verlo en la PC y en la TV del local."""

from datetime import datetime
from datetime import timezone as dt_timezone

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from config.permisos import solo_dueno

from . import logros, muro
from .models import Logro, LogroDado, LogroMuro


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


@solo_dueno
@require_POST
def anular_logro(request, pk):
    dado = get_object_or_404(LogroDado, pk=pk)
    muro.anular(dado, request.user)
    messages.info(request, f"Anulado «{dado.logro}» de {dado.cliente}: se le quitó el premio.")
    return redirect("consolas:muro_admin")


def _muro(cuantos: int) -> dict:
    return {"catalogo": LogroMuro.objects.filter(activo=True), "lideres": muro.lideres_del_mes(), "automaticos": logros.para_el_muro(),
            "ultimos": LogroDado.objects.filter(anulado=False).select_related("logro", "cliente")[:cuantos]}


def muro_pantalla(request):
    """Para la TV del local: misiones, últimos logros y líderes del mes."""
    return render(request, "consolas/muro.html", _muro(8))


# Se ve sin iniciar sesión: Printable solo atiende a esta PC (127.0.0.1) y el muro solo muestra
# nombres y logros (nada de dinero ni botones). Así la TV no se sale cuando vence una sesión.
def _evento_tv(cliente, titulo, texto, icono, fecha):
    return {"cliente": cliente, "titulo": titulo, "texto": texto, "icono": icono, "t": fecha.timestamp(),
            "svg": render_to_string("consolas/_icono_logro.html", {"icono": icono})}


@login_not_required
def muro_tv(request):
    return render(request, "consolas/muro_tv.html", {**_muro(6), "ahora": timezone.now().timestamp()})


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
