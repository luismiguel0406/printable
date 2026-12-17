from django.conf import settings
from django.db import models

from .datos import vacio


def _vacio():
    return vacio()


class Curriculum(models.Model):
    cliente = models.CharField(max_length=80)
    telefono = models.CharField(max_length=40, blank=True)
    datos = models.JSONField(default=_vacio)
    plantilla = models.CharField(max_length=30, default="clasica")
    foto = models.ImageField(upload_to="curriculos/fotos/", blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-actualizado"]

    def get_plantilla_display(self):
        from .plantillas import PLANTILLAS

        from .views import WORD_FABRICA

        if self.plantilla in WORD_FABRICA:
            return WORD_FABRICA[self.plantilla][0]
        if self.plantilla.startswith("word-"):
            p = PlantillaWord.objects.filter(pk=self.plantilla[5:]).first() if self.plantilla[5:].isdigit() else None
            return f"{p.nombre} (Word)" if p else "Clásica"
        return PLANTILLAS.get(self.plantilla, self.plantilla)

    def __str__(self):
        return self.cliente


class Transcripcion(models.Model):
    """Un audio (o texto pegado) del cliente convertido en texto para llenar el currículum."""

    curriculum = models.ForeignKey(Curriculum, on_delete=models.CASCADE, related_name="transcripciones")
    tipo = models.CharField(max_length=10, choices=[("audio", "Audio"), ("texto", "Texto")], default="audio")
    nombre = models.CharField(max_length=120)
    archivo = models.FileField(upload_to="curriculos/audios/", blank=True)
    orden = models.PositiveIntegerField(default=0)
    estado = models.CharField(max_length=12, default="pendiente",
                              choices=[("pendiente", "Pendiente"), ("procesando", "Transcribiendo"),
                                       ("listo", "Listo"), ("error", "Error")])
    texto = models.TextField(blank=True)
    error = models.CharField(max_length=300, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["orden", "pk"]


class PlantillaWord(models.Model):
    """Plantilla propia del dueño: un .docx con marcas {{ nombre }}, {%p for e in experiencia %}…"""

    nombre = models.CharField(max_length=60)
    archivo = models.FileField(upload_to="curriculos/plantillas/")
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]

    @property
    def clave(self) -> str:
        return f"word-{self.pk}"


class ConfigCurriculos(models.Model):
    """Precios del servicio (solo el dueño los cambia)."""

    precio_hacer = models.DecimalField("hacer currículum", max_digits=10, decimal_places=2, default=0)
    precio_actualizar = models.DecimalField("actualizar currículum", max_digits=10, decimal_places=2, default=0)
    # nombres con los que Word firma los documentos hechos en la PC del negocio (autor / modificado por)
    autores_negocio = models.CharField(max_length=300, blank=True)

    @classmethod
    def cargar(cls) -> "ConfigCurriculos":
        cfg, nuevo = cls.objects.get_or_create(pk=1)
        if nuevo and not cfg.autores_negocio:
            import os

            if os.name == "nt":  # de entrada, el usuario y el nombre de esta PC
                nombres = {os.environ.get("USERNAME", ""), os.environ.get("COMPUTERNAME", "")} - {""}
                cfg.autores_negocio = ",".join(sorted(n.lower() for n in nombres))
                cfg.save(update_fields=["autores_negocio"])
        return cfg

    def lista_autores(self) -> list[str]:
        return [a for a in (self.autores_negocio or "").split(",") if a]


class CobroCurriculum(models.Model):
    curriculum = models.ForeignKey(Curriculum, on_delete=models.PROTECT, related_name="cobros", null=True, blank=True)
    documento = models.CharField(max_length=255, blank=True)  # cobros de currículums hechos fuera de la pantalla
    tipo = models.CharField(max_length=12, choices=[("hacer", "Hacer currículum"), ("actualizar", "Actualizar currículum")])
    total = models.DecimalField(max_digits=10, decimal_places=2)
    huella = models.CharField(max_length=64, blank=True)  # los datos que quedaron pagados
    telefono = models.CharField(max_length=20, blank=True)  # de quién es (documentos de fuera): primer teléfono
    correo = models.CharField(max_length=120, blank=True)   # y primer correo del documento
    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    anulada = models.BooleanField(default=False)

    class Meta:
        ordering = ["-fecha", "-pk"]


class HuellaDocumento(models.Model):
    """Texto de un documento ya pagado: un PDF que hizo Printable o un documento de fuera que se cobró."""
    huella = models.CharField(max_length=64, db_index=True)
    curriculum = models.ForeignKey(Curriculum, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    cobro = models.ForeignKey(CobroCurriculum, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    fecha = models.DateTimeField(auto_now_add=True)
