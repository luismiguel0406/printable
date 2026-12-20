from django.db import models


class ConfigIA(models.Model):
    """La clave de Gemini NO está aquí: vive en la carpeta protegida (solo la lee el vigilante)."""

    clave_guardada = models.BooleanField(default=False)
    modelo = models.CharField(max_length=60, blank=True)      # el que eligió la prueba (el Flash vigente)
    prueba_pedida = models.BooleanField(default=False)
    prueba_resultado = models.CharField(max_length=300, blank=True)
    probado = models.DateTimeField(null=True, blank=True)

    @classmethod
    def cargar(cls) -> "ConfigIA":
        return cls.objects.get_or_create(pk=1)[0]

    @property
    def lista(self) -> bool:
        return self.clave_guardada and bool(self.modelo)
