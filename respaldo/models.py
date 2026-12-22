from datetime import time

from django.db import models


class ConfigRespaldo(models.Model):
    """Dónde y a qué hora se hace el respaldo diario. Vacío = todavía no se ha activado."""

    ruta = models.CharField(max_length=400, blank=True)
    marca = models.CharField(max_length=40, blank=True)  # la misma que está escrita en la carpeta de destino
    hora = models.TimeField(default=time(20, 0))
    por_decidir = models.BooleanField(default=False)  # la carpeta ya traía un respaldo: ¿restaurarlo o seguir encima?
    creado = models.DateTimeField(null=True, blank=True)
    ultimo_ok = models.DateTimeField(null=True, blank=True)
    ultimo_intento = models.DateTimeField(null=True, blank=True)
    ultimo_error = models.CharField(max_length=400, blank=True)
    resumen = models.CharField(max_length=400, blank=True)
    restaurado = models.CharField(max_length=400, blank=True)  # resultado de la última restauración

    @classmethod
    def cargar(cls) -> "ConfigRespaldo":
        return cls.objects.get_or_create(pk=1)[0]
