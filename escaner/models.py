from django.conf import settings
from django.db import models


class Escaneo(models.Model):
    ESTADOS = [("borrador", "En curso"), ("cobrado", "Cobrado"), ("descartado", "Descartado")]

    creado = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    color = models.BooleanField(default=True)
    dpi = models.PositiveSmallIntegerField(default=200)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="borrador")
    paginas = models.PositiveSmallIntegerField(default=0)
    archivo = models.CharField(max_length=400, blank=True)  # ruta dentro de la carpeta de escaneos
    venta = models.ForeignKey("papeleria.Venta", null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-creado"]


class PaginaEscaneada(models.Model):
    escaneo = models.ForeignKey(Escaneo, on_delete=models.CASCADE, related_name="hojas")
    numero = models.PositiveSmallIntegerField()
    imagen = models.ImageField(upload_to="escaneos/paginas/%Y/%m/")

    class Meta:
        ordering = ["numero"]
