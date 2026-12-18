from django.conf import settings
from django.db import models

from .tipos import TIPOS

OPCIONES_TIPO = [(k, t.nombre) for k, t in TIPOS.items()]


class Empresa(models.Model):
    """Lo último que se escribió para una empresa, para autocompletar la próxima carta."""

    nombre = models.CharField(max_length=120, unique=True)
    firmante = models.CharField(max_length=120, blank=True)
    cargo_firmante = models.CharField(max_length=120, blank=True)
    ciudad = models.CharField(max_length=120, blank=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]


class Carta(models.Model):
    tipo = models.CharField(max_length=20, choices=OPCIONES_TIPO, default="trabajo")
    persona = models.CharField(max_length=80, blank=True)
    empresa = models.CharField(max_length=120, blank=True)
    datos = models.JSONField(default=dict)
    plantilla = models.CharField(max_length=20, default="fabrica")  # fabrica | word-<pk>
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-actualizado"]

    def __str__(self):
        return f"{self.get_tipo_display()} — {self.persona}"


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
    carta = models.ForeignKey(Carta, on_delete=models.PROTECT, related_name="cobros", null=True, blank=True)
    documento = models.CharField(max_length=255, blank=True)  # cartas hechas fuera de Printable, cobradas en Imprimir
    total = models.DecimalField(max_digits=10, decimal_places=2)
    huella = models.CharField(max_length=64, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    anulada = models.BooleanField(default=False)

    class Meta:
        ordering = ["-fecha", "-pk"]


class HuellaCarta(models.Model):
    """Texto de una carta ya pagada: un PDF que hizo Printable o una carta de fuera que se cobró en Imprimir."""

    huella = models.CharField(max_length=64, db_index=True)
    carta = models.ForeignKey(Carta, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    cobro = models.ForeignKey(CobroCarta, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    fecha = models.DateTimeField(auto_now_add=True)
