"""Conexión con PayPal (Transaction Search). El Secret NO está aquí: lo guarda el vigilante en la carpeta protegida."""

from django.db import models

PLATAFORMAS = [("pagostore", "PagoStore"), ("roblox", "Roblox")]


class ConfigPayPal(models.Model):
    client_id = models.CharField("Client ID", max_length=200, blank=True)
    secret_guardado = models.BooleanField(default=False)
    texto_pagostore = models.CharField("texto que identifica PagoStore", max_length=60, default="Garena")
    texto_roblox = models.CharField("texto que identifica Roblox", max_length=60, default="Roblox")
    prueba_pedida = models.BooleanField(default=False)
    prueba_resultado = models.CharField(max_length=300, blank=True)
    ultimo_dia = models.DateField(null=True, blank=True)  # último día en que corrió la sincronización diaria
    ultima_sincronizacion = models.DateTimeField(null=True, blank=True)
    ultimo_intento = models.DateTimeField(null=True, blank=True)
    ultimo_error = models.CharField(max_length=300, blank=True)

    @classmethod
    def cargar(cls) -> "ConfigPayPal":
        return cls.objects.get_or_create(pk=1)[0]

    @property
    def lista(self) -> bool:
        return bool(self.client_id and self.secret_guardado)


class TransaccionPayPal(models.Model):
    id_paypal = models.CharField(max_length=40, unique=True)
    fecha = models.DateTimeField()
    monto = models.DecimalField(max_digits=12, decimal_places=2)  # negativo = cargo (pagaste)
    moneda = models.CharField(max_length=3)
    contraparte = models.CharField(max_length=200, blank=True)
    descripcion = models.CharField(max_length=300, blank=True)
    codigo = models.CharField(max_length=10, blank=True)
    estado = models.CharField(max_length=5, blank=True)
    plataforma = models.CharField(max_length=20, choices=PLATAFORMAS, blank=True)
    plataforma_manual = models.BooleanField(default=False)
    crudo = models.TextField(blank=True)

    class Meta:
        ordering = ["-fecha"]
