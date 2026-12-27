from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Consola(models.Model):
    nombre = models.CharField(max_length=80)
    imagen = models.ImageField(upload_to="consolas/", blank=True)
    precio_hora = models.DecimalField("precio por hora", max_digits=8, decimal_places=2)
    precio_media_hora = models.DecimalField("precio por media hora", max_digits=8, decimal_places=2)
    # Con 1 o 2 controles se cobra el precio normal; desde el 3.º, cada control suma esto.
    extra_control_hora = models.DecimalField("control extra por hora", max_digits=8, decimal_places=2, default=0)
    extra_control_media_hora = models.DecimalField("control extra por media hora", max_digits=8, decimal_places=2, default=0)
    activa = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["orden", "nombre"]

    def __str__(self):
        return self.nombre

    def alquiler_activo(self):
        return self.alquileres.filter(estado="activo").first()


class Cliente(models.Model):
    """Cliente de consolas con su tarjeta de fidelidad (Club 5+1 o Plan Black)."""

    PLANES = [("club", "Club 5+1"), ("black", "Plan Black")]

    nombre = models.CharField(max_length=120)
    telefono = models.CharField(max_length=20, blank=True)  # solo dígitos; opcional, no se repite
    plan = models.CharField(max_length=5, choices=PLANES, default="club")
    minutos = models.PositiveIntegerField(default=0)  # avance de la tarjeta en curso
    gratis = models.PositiveIntegerField("horas gratis", default=0)
    aviso_black = models.BooleanField(default=False)  # falta entregarle la tarjeta negra
    regalo_min = models.PositiveIntegerField("minutos gratis de premio", default=0)  # logros (Recluta, Racha)
    referido_por = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="reclutas")
    recluta_pagado = models.BooleanField(default=False)  # ya se premió a quien lo trajo
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(fields=["telefono"], condition=~models.Q(telefono=""), name="telefono_cliente_unico")
        ]

    def __str__(self):
        return self.nombre

    @property
    def telefono_legible(self) -> str:
        t = self.telefono
        return f"{t[:3]}-{t[3:6]}-{t[6:]}" if len(t) == 10 else t


class Logro(models.Model):
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name="logros")
    codigo = models.CharField(max_length=20)
    fecha = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cliente", "codigo"], name="logro_unico")]
        ordering = ["fecha"]

    @property
    def info(self):
        from .logros import info

        return info(self.codigo)


class TarjetaCompletada(models.Model):
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name="tarjetas")
    plan = models.CharField(max_length=5)
    fecha = models.DateTimeField()


class Alquiler(models.Model):
    ESTADOS = [("activo", "En uso"), ("terminado", "Terminado"), ("cancelado", "Cancelado")]

    consola = models.ForeignKey(Consola, on_delete=models.PROTECT, related_name="alquileres")
    inicio = models.DateTimeField()
    fin = models.DateTimeField()
    minutos = models.PositiveIntegerField()
    total = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    estado = models.CharField(max_length=10, choices=ESTADOS, default="activo")
    terminado_en = models.DateTimeField(null=True, blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    cliente = models.ForeignKey(Cliente, null=True, blank=True, on_delete=models.SET_NULL, related_name="alquileres")
    premio = models.BooleanField(default=False)  # usa tiempo gratis (hora gratis o 30 min de premio)
    minutos_gratis = models.PositiveIntegerField(default=0)  # los primeros N minutos no se cobran
    controles = models.PositiveSmallIntegerField(default=1)
    jugadores = models.ManyToManyField(Cliente, blank=True, related_name="alquileres_jugados")  # además del cliente
    acreditado = models.PositiveIntegerField(default=0)  # minutos sumados a la tarjeta de CADA jugador con nombre
    # Al reanudar, `fin` se corre lo que duró la pausa. En pausa sigue «activo»: la consola no se puede alquilar a otro.
    pausado_desde = models.DateTimeField(null=True, blank=True)
    pausado = models.DurationField("tiempo en pausa", default=timedelta(0))  # pausas ya terminadas
    pausas = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-inicio"]
        constraints = [
            models.UniqueConstraint(fields=["consola"], condition=models.Q(estado="activo"), name="un_alquiler_activo_por_consola")
        ]

    @property
    def reloj(self):
        """La hora para este alquiler: detenida mientras está en pausa."""
        return self.pausado_desde or timezone.now()

    @property
    def inicio_de_juego(self):
        """El inicio corrido lo que duraron las pausas: de aquí a `fin` solo hay tiempo de juego."""
        return self.inicio + self.pausado

    @property
    def tiempo_pausado(self) -> timedelta:
        """Todo lo que ha estado en pausa, contando la de ahora."""
        return self.pausado + (timezone.now() - self.pausado_desde if self.pausado_desde else timedelta(0))


class LogroMuro(models.Model):
    """Logro de juego del «Muro de los logros». Printable no lo ve: lo da el dueño o el empleado."""

    PREMIOS = [("minutos", "Minutos gratis"), ("sello", "1 sello en la tarjeta (1 hora)")]

    nombre = models.CharField(max_length=60)
    juego = models.CharField(max_length=80, blank=True)
    mision = models.CharField("misión", max_length=240)
    premio_tipo = models.CharField("premio", max_length=8, choices=PREMIOS, default="minutos")
    premio_minutos = models.PositiveIntegerField("minutos gratis", default=15)
    equipo = models.BooleanField("de equipo", default=False)
    activo = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["orden", "nombre"]

    def __str__(self):
        return self.nombre

    @property
    def premio_texto(self) -> str:
        if self.premio_tipo == "sello":
            return "1 sello extra en la tarjeta"
        return f"{self.premio_minutos} min gratis" + (" para cada uno" if self.equipo else "")


class LogroDado(models.Model):
    logro = models.ForeignKey(LogroMuro, on_delete=models.PROTECT, related_name="dados")
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name="logros_muro")
    alquiler = models.ForeignKey(Alquiler, null=True, blank=True, on_delete=models.SET_NULL)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    fecha = models.DateTimeField()
    premio_tipo = models.CharField(max_length=8)
    premio_minutos = models.PositiveIntegerField(default=0)
    anulado = models.BooleanField(default=False)
    anulado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-fecha"]
