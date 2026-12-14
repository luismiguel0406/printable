from decimal import Decimal

from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from config.permisos import solo_dueno
from trabajos.resumen import inicio_de_hoy, resumen_del_dia

from .models import JUEGOS, Paquete, VentaMoneda


class VentaForm(forms.Form):
    """El precio sale del paquete; el empleado solo pone el jugador y lo que costó hoy."""

    paquete = forms.ModelChoiceField(queryset=Paquete.objects.filter(activo=True),
                                     error_messages={"required": "Elige un paquete.",
                                                     "invalid_choice": "Ese paquete ya no está a la venta. Recarga la página."})
    jugador = forms.CharField(max_length=60, strip=True,
                              error_messages={"required": "Escribe el ID o usuario del jugador."})
    costo = forms.DecimalField(min_value=0, max_value=Decimal("999999.99"), max_digits=8, decimal_places=2,
                               error_messages={"required": "Escribe cuánto te costó la recarga."})
    referencia = forms.CharField(max_length=60, required=False, strip=True)


class PaqueteForm(forms.ModelForm):
    precio = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2)
    costo = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2)

    class Meta:
        model = Paquete
        fields = ["juego", "nombre", "precio", "costo"]

    def clean_nombre(self):
        nombre = self.cleaned_data["nombre"].strip()
        juego = self.data.get("juego")
        if Paquete.objects.filter(juego=juego, nombre__iexact=nombre).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f"El paquete «{nombre}» ya existe en ese juego.")
        return nombre


def _pantalla(request, form=None, status=200):
    hoy = inicio_de_hoy()
    ventas = VentaMoneda.objects.filter(fecha__gte=hoy).select_related("usuario")
    validas = [v for v in ventas if not v.anulada]
    q = request.GET.get("q", "").strip()[:60]
    buscadas = VentaMoneda.objects.filter(jugador__icontains=q)[:50] if q else None
    return render(request, "monedas/vender.html", {
        "form": form,
        "juegos": JUEGOS,
        "paquetes": Paquete.objects.filter(activo=True),
        "ventas": ventas[:100],
        "total_hoy": sum((v.total for v in validas), Decimal("0")),
        "ganancia_hoy": sum((v.ganancia for v in validas), Decimal("0")),
        "q": q, "buscadas": buscadas,
        "resumen": resumen_del_dia(),
    }, status=status)


def vender(request):
    if request.method != "POST":
        return _pantalla(request)
    form = VentaForm(request.POST)
    if not form.is_valid():
        return _pantalla(request, form)
    p, d = form.cleaned_data["paquete"], form.cleaned_data
    v = VentaMoneda.objects.create(usuario=request.user if request.user.is_authenticated else None, paquete=p,
                                   juego=p.juego, nombre=p.nombre, total=p.precio, costo=d["costo"],
                                   jugador=d["jugador"], referencia=d["referencia"])
    messages.success(request, f"{p} para {v.jugador}: RD$ {v.total:,.2f} (ganancia RD$ {v.ganancia:,.2f})")
    return redirect("monedas:vender")


@solo_dueno
@require_POST
def anular(request, pk):
    v = get_object_or_404(VentaMoneda, pk=pk)
    v.anulada = True
    v.save(update_fields=["anulada"])
    messages.info(request, f"Recarga de RD$ {v.total:,.2f} para {v.jugador} anulada.")
    return redirect("monedas:vender")


@solo_dueno
def paquetes(request):
    form = PaqueteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Paquete «{form.instance}» agregado.")
        return redirect("monedas:paquetes")
    return render(request, "monedas/paquetes.html", {"form": form, "juegos": JUEGOS,
                                                     "paquetes": Paquete.objects.all()})


@solo_dueno
@require_POST
def paquete_editar(request, pk):
    paquete = get_object_or_404(Paquete, pk=pk)
    form = PaqueteForm(request.POST, instance=paquete)
    if form.is_valid():
        form.save()
        messages.success(request, f"Paquete «{paquete}» guardado.")
    else:
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
    return redirect("monedas:paquetes")


@solo_dueno
@require_POST
def paquete_activo(request, pk):
    paquete = get_object_or_404(Paquete, pk=pk)
    paquete.activo = not paquete.activo
    paquete.save(update_fields=["activo"])
    return redirect("monedas:paquetes")
