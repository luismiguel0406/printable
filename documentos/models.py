from django.db import models


class ConfigDocumentos(models.Model):
    """Dónde se guardan los currículums y las cartas (una carpeta de la PC). Vacío = la de siempre."""

    ruta = models.CharField(max_length=400, blank=True)

    @classmethod
    def cargar(cls) -> "ConfigDocumentos":
        return cls.objects.get_or_create(pk=1)[0]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        from .carpeta import olvidar_raiz

        olvidar_raiz()
