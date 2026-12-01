"""Formulario de entrada con freno a los intentos (revisión de seguridad #5).

Tras 5 claves equivocadas para un mismo usuario, ese usuario queda bloqueado 5 minutos,
aunque luego escriban la clave correcta. Acertar antes de llegar al límite reinicia la cuenta.
"""

import time

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache


def _clave(usuario: str) -> str:
    return f"entrar:{(usuario or '').strip().lower()}"


class FormularioEntrar(AuthenticationForm):
    def clean(self):
        usuario = self.cleaned_data.get("username") or self.data.get("username", "")
        clave = _clave(usuario)
        estado = cache.get(clave) or {"fallos": 0, "hasta": 0}
        ahora = time.time()
        if estado["hasta"] > ahora:
            minutos = max(1, round((estado["hasta"] - ahora) / 60))
            raise forms.ValidationError(
                f"Demasiados intentos con este usuario. Espera {minutos} min y vuelve a intentar.",
                code="bloqueado",
            )
        try:
            datos = super().clean()
        except forms.ValidationError:
            fallos = (estado["fallos"] if estado["hasta"] == 0 else 0) + 1
            hasta = ahora + settings.BLOQUEO_ENTRAR_SEGUNDOS if fallos >= settings.INTENTOS_ENTRAR else 0
            cache.set(clave, {"fallos": 0 if hasta else fallos, "hasta": hasta}, settings.BLOQUEO_ENTRAR_SEGUNDOS * 2)
            raise
        cache.delete(clave)
        return datos
