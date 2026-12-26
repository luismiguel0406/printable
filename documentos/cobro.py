"""La regla del cobro, igual para currículums y cartas: reimprimir sin cambios no se cobra, los cambios del mismo día
van incluidos y los cambios de otro día son otro cobro. Cada uno pone su precio y su huella."""

from django.utils import timezone


class SinPrecio(Exception):
    pass


def usuario_de(request_user):
    return request_user if getattr(request_user, "is_authenticated", False) else None


def vigente(doc):
    """El último cobro sin anular del documento."""
    return doc.cobros.filter(anulada=False).order_by("-fecha", "-pk").first() if doc.pk else None


def vigentes(clase, docs) -> dict:
    """Lo mismo para muchos documentos, con una sola consulta (para las listas)."""
    ultimos = {}
    for c in clase.cobros_de([d.pk for d in docs]).filter(anulada=False).order_by("-fecha", "-pk"):
        ultimos.setdefault(getattr(c, clase.CAMPO_COBRO), c)
    return ultimos


def al_dia(doc, ultimo, huella) -> bool:
    return bool(ultimo) and (timezone.localdate(ultimo.fecha) == timezone.localdate() or ultimo.huella == huella(doc))


def cubrir_cambios(ultimo, huella: str) -> None:
    """Cambios del mismo día: quedan cubiertos por ese cobro."""
    if ultimo and ultimo.huella != huella:
        type(ultimo).objects.filter(pk=ultimo.pk).update(huella=huella)


def cobrar(doc, estado, huella, usuario, sin_precio: str, **campos):
    """Registra el cobro que toque. Devuelve None si ya estaba al día."""
    if estado.al_dia:
        cubrir_cambios(estado.ultimo, huella(doc))
        return None
    if estado.precio <= 0:
        raise SinPrecio(sin_precio)
    return doc.cobros.model.objects.create(**{doc.CAMPO_COBRO: doc.pk}, total=estado.precio, huella=huella(doc),
                                           usuario=usuario_de(usuario), **campos)
