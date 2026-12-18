from django.conf import settings
from django.db import models

from .tipos import TIPOS

OPCIONES_TIPO = [(k, t.nombre) for k, t in TIPOS.items()]


class PlantillaCarta(models.Model):
    """Plantilla Word propia del dueño para un tipo de carta."""

    tipo = models.CharField(max_length=20, choices=OPCIONES_TIPO)
    nombre = models.CharField(max_length=60)
    archivo = models.FileField(upload_to="cartas/plantillas/")
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["tipo", "pk"]

    @property
    def clave(self) -> str:
        return f"word-{self.pk}"


class ConfigCartas(models.Model):
    precio = models.DecimalField("precio por carta", max_digits=10, decimal_places=2, default=0)

    @classmethod
    def cargar(cls) -> "ConfigCartas":
        return cls.objects.get_or_create(pk=1)[0]


class CobroCarta(models.Model):
    carta_codigo = models.CharField(max_length=12, blank=True, db_index=True)  # carta de la carpeta de documentos
    tipo = models.CharField(max_length=20, blank=True)       # para el Historial, aunque la carpeta ya no esté
    documento = models.CharField(max_length=255, blank=True)  # a quién (o el archivo, si se hizo fuera de Printable)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    huella = models.CharField(max_length=64, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    anulada = models.BooleanField(default=False)

    class Meta:
        ordering = ["-fecha", "-pk"]

    @property
    def nombre_tipo(self) -> str:
        return TIPOS[self.tipo].nombre if self.tipo in TIPOS else "Carta"


class HuellaCarta(models.Model):
    """Texto de una carta ya pagada: un PDF que hizo Printable o una carta de fuera que se cobró en Imprimir."""

    huella = models.CharField(max_length=64, db_index=True)
    carta_codigo = models.CharField(max_length=12, blank=True)
    cobro = models.ForeignKey(CobroCarta, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    fecha = models.DateTimeField(auto_now_add=True)
