"""Recargas de juegos (diamantes de Free Fire, Robux): cada venta guarda su costo real del día."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

JUEGOS = [("freefire", "Free Fire"), ("roblox", "Roblox")]


class Paquete(models.Model):
    juego = models.CharField(max_length=20, choices=JUEGOS)
    nombre = models.CharField(max_length=60)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    costo = models.DecimalField("costo habitual", max_digits=10, decimal_places=2)
    activo = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["juego", "orden", "precio"]
        constraints = [models.UniqueConstraint("juego", Lower("nombre"), name="paquete_nombre_unico_por_juego")]

    def __str__(self):
        return f"{self.get_juego_display()} {self.nombre}"


class VentaMoneda(models.Model):
    """Nombre y precio se copian al vender: cambiar el paquete no altera ventas viejas."""

    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    paquete = models.ForeignKey(Paquete, null=True, on_delete=models.SET_NULL)
    juego = models.CharField(max_length=20, choices=JUEGOS)
    nombre = models.CharField(max_length=60)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    costo = models.DecimalField(max_digits=10, decimal_places=2)
    jugador = models.CharField("ID o usuario del jugador", max_length=60)
    referencia = models.CharField(max_length=60, blank=True)
    anulada = models.BooleanField(default=False)

    class Meta:
        ordering = ["-fecha"]

    @property
    def ganancia(self) -> Decimal:
        return (self.total or Decimal("0")) - (self.costo or Decimal("0"))
