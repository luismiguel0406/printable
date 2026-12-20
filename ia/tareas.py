"""La IA en el vigilante (servicio de Windows): es el único que puede leer la clave de Gemini."""
import logging

from django.utils import timezone

from cuadre import secreto

from . import gemini, llenar
from .models import ConfigIA

log = logging.getLogger(__name__)
NOMBRE = "gemini"


def _al_guardar(guardada: bool) -> None:
    ConfigIA.objects.update_or_create(pk=1, defaults={"clave_guardada": guardada, "modelo": "",
                                                      "prueba_pedida": guardada, "prueba_resultado": ""})


def _probar(config: ConfigIA, clave: str) -> None:
    try:
        modelo = gemini.elegir_modelo(clave)
        cambios = {"modelo": modelo, "prueba_resultado": f"Conectado. Usando {modelo}."}
    except gemini.ErrorIA as e:
        cambios = {"modelo": "", "prueba_resultado": str(e)[:300]}
    ConfigIA.objects.filter(pk=config.pk).update(prueba_pedida=False, probado=timezone.now(), **cambios)


def tick(proteger=secreto.proteger_windows) -> None:
    secreto.absorber_pendiente(proteger, nombre=NOMBRE, al_guardar=_al_guardar)
    config = ConfigIA.cargar()
    if not config.clave_guardada:
        return
    clave = secreto.leer(NOMBRE)
    if not clave:
        return
    if config.prueba_pedida or not config.modelo:
        if config.prueba_pedida or not config.probado or (timezone.now() - config.probado).total_seconds() > 300:
            _probar(config, clave)
            config.refresh_from_db()
    if not config.modelo:
        return
    from curriculos import transcribir

    transcribir.procesar_pendientes()
    llenar.procesar(clave, config.modelo)
