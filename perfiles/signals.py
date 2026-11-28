from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import PerfilImpresion
from .tramos import crear_iniciales


@receiver(post_save, sender=PerfilImpresion)
def tramos_iniciales(sender, instance, created, raw=False, **kwargs):
    if created and not raw and not getattr(instance, "_sin_tramos_iniciales", False):
        crear_iniciales(instance)
