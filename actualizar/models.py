from django.db import models


class ConfigActualizacion(models.Model):
    """La última versión publicada que se vio en GitHub."""

    version = models.CharField(max_length=30, blank=True)
    url = models.CharField(max_length=300, blank=True)
    huella = models.CharField(max_length=64, blank=True)  # SHA-256 del instalador
    tamano = models.PositiveBigIntegerField(default=0)
    novedades = models.TextField(blank=True)
    revisado = models.DateTimeField(null=True, blank=True)
    intento = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True)

    @classmethod
    def cargar(cls) -> "ConfigActualizacion":
        return cls.objects.get_or_create(pk=1)[0]
