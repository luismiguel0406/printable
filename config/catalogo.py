"""Lo que se repite en las pantallas donde el dueño administra lo que vende."""

from django.contrib import messages
from django.shortcuts import get_object_or_404


def errores(form) -> str:
    return " ".join(e for errs in form.errors.values() for e in errs)


def guardar_cambios(request, form, texto: str, avisar=messages.info) -> None:
    """`texto` lleva {} donde va el nombre de lo guardado."""
    if form.is_valid():
        form.save()
        avisar(request, texto.format(form.instance))
    else:
        messages.error(request, errores(form))


def alternar(modelo, pk, campo: str = "activo") -> None:
    objeto = get_object_or_404(modelo, pk=pk)
    setattr(objeto, campo, not getattr(objeto, campo))
    objeto.save(update_fields=[campo])


def anular(modelo, pk):
    """La venta queda en el historial, pero ya no cuenta en la caja."""
    venta = get_object_or_404(modelo, pk=pk)
    venta.anulada = True
    venta.save(update_fields=["anulada"])
    return venta
