from django.conf import settings
from django.db import models



def _vacio():  # lo usan las migraciones viejas
    from .datos import vacio

    return vacio()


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

    def precio(self, tipo: str):
        return self.precio_actualizar if tipo == "actualizar" else self.precio_hacer

    def lista_autores(self) -> list[str]:
        return [a for a in (self.autores_negocio or "").split(",") if a]


class CobroCurriculum(models.Model):
    curriculum_codigo = models.CharField(max_length=12, blank=True, db_index=True)  # currículum de la carpeta de documentos
    documento = models.CharField(max_length=255, blank=True)  # a quién / qué archivo (Historial y cuadre)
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
    curriculum_codigo = models.CharField(max_length=12, blank=True)
    cobro = models.ForeignKey(CobroCurriculum, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    fecha = models.DateTimeField(auto_now_add=True)
