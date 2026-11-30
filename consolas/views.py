from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from config.permisos import solo_dueno

from . import servicios
from .models import Alquiler, Consola

OPCIONES = [(30, "30 min"), (60, "1 h"), (120, "2 h")]


class ConsolaForm(forms.ModelForm):
    precio_hora = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2, label="Precio por hora (RD$)")
    precio_media_hora = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2, label="Precio por media hora (RD$)")

    class Meta:
        model = Consola
        fields = ["nombre", "imagen", "precio_hora", "precio_media_hora"]


def _tarjetas():
    tarjetas = []
    for c in Consola.objects.filter(activa=True):
        tarjetas.append({
            "consola": c,
            "alquiler": c.alquiler_activo(),
            "opciones": [(m, texto, servicios.precio_por_minutos(c, m)) for m, texto in OPCIONES],
        })
    return tarjetas


def lista(request):
    return render(request, "consolas/lista.html", {"tarjetas": _tarjetas()})


def tarjetas(request):
    return render(request, "consolas/_tarjetas.html", {"tarjetas": _tarjetas()})


@require_POST
def iniciar(request, pk):
    consola = get_object_or_404(Consola, pk=pk, activa=True)
    minutos = servicios.minutos_validos(request.POST.get("minutos"))
    if minutos is None:
        messages.error(request, "Elige un tiempo en bloques de 30 minutos (máximo 12 horas).")
    else:
        alquiler = servicios.iniciar(consola, minutos, request.user)
        if alquiler is None:
            messages.error(request, f"{consola} ya está en uso.")
        else:
            messages.info(request, f"{consola}: {minutos} min, RD$ {alquiler.total:,.2f}")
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
    servicios.terminar(alquiler)
    if alquiler.minutos == 0:
        messages.info(request, f"{alquiler.consola} quedó libre. Terminó en los primeros 2 minutos: no se cobra.")
    else:
        messages.info(request, f"{alquiler.consola} quedó libre. Se cobran {alquiler.minutos} min: RD$ {alquiler.total:,.2f}")
    if not antes_de_tiempo:
        return redirect("consolas:lista")  # el «GAME OVER» ya salió cuando se acabó el tiempo
    # Terminada antes de tiempo: el navegador muestra el «GAME OVER».
    return redirect(f"{reverse('consolas:lista')}?evento=terminar&consola={alquiler.consola_id}")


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
