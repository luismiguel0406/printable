"""Clientes del club: buscarlos, su ficha y corregir sus datos."""

from django import forms
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from config.permisos import solo_dueno

from . import fidelidad, logros, tarjeta
from .models import Cliente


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
    filas = [(c, tarjeta.xp(c)) for c in lista_.prefetch_related("logros")[:200]]
    return render(request, "consolas/clientes.html", {"filas": filas, "q": q})


def cliente(request, pk):
    """Ficha del cliente: tarjeta, racha, vitrina de logros, amigos que trajo e historial."""
    c = get_object_or_404(Cliente, pk=pk)
    vitrina = logros.vitrina(c)
    return render(request, "consolas/cliente.html", {
        "cliente": c, "xp": tarjeta.xp(c), "vitrina": vitrina,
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


@require_POST
def entregada(request, pk):
    Cliente.objects.filter(pk=pk).update(aviso_black=False)
    return redirect("consolas:lista")
