from datetime import time

from django.db import models


class ConfigCuadre(models.Model):
    """Cuadre diario por correo. La contraseña de Gmail NO está aquí: la guarda el vigilante en una carpeta protegida."""

    activo = models.BooleanField(default=False)
    hora = models.TimeField(default=time(21, 0))
    remitente = models.EmailField("Gmail que envía", blank=True)
    destinatarios = models.TextField("enviar a", blank=True)  # separados por coma
    clave_guardada = models.BooleanField(default=False)
    ultimo_dia = models.DateField(null=True, blank=True)  # último día cuyo cuadre se envió
    ultimo_envio = models.DateTimeField(null=True, blank=True)
    ultimo_intento = models.DateTimeField(null=True, blank=True)
    ultimo_error = models.TextField(blank=True)
    prueba_pedida = models.BooleanField(default=False)
    prueba_resultado = models.CharField(max_length=300, blank=True)

    @classmethod
    def cargar(cls) -> "ConfigCuadre":
        return cls.objects.get_or_create(pk=1)[0]

    def lista_destinatarios(self) -> list[str]:
        import re

        return [d for d in re.split(r"[,;\s]+", self.destinatarios or "") if d]
