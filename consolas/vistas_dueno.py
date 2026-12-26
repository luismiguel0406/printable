"""Las consolas del local y sus precios (solo el dueño)."""

from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from config import catalogo
from config.permisos import solo_dueno

from .models import Consola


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
    catalogo.guardar_cambios(request, form, "Consola «{}» guardada.")
    return redirect("consolas:administrar")


@solo_dueno
@require_POST
def activa(request, pk):
    catalogo.alternar(Consola, pk, "activa")
    return redirect("consolas:administrar")
