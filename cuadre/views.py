from django import forms
from django.contrib import messages
from django.shortcuts import redirect, render

from config.permisos import solo_dueno

from . import secreto
from .models import ConfigCuadre


class CuadreForm(forms.ModelForm):
    clave = forms.CharField(label="Contraseña de aplicación de Gmail", required=False, strip=True,
                            widget=forms.PasswordInput(attrs={"autocomplete": "new-password", "placeholder": "16 letras"}),
                            help_text="Déjala vacía para conservar la que ya está guardada.")

    class Meta:
        model = ConfigCuadre
        fields = ["activo", "hora", "remitente", "destinatarios"]
        labels = {"activo": "Enviar el cuadre todos los días", "hora": "Hora de envío",
                  "destinatarios": "Enviar a (separa varios con coma)"}
        widgets = {"hora": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
                   "destinatarios": forms.TextInput(attrs={"placeholder": "correo@ejemplo.com"})}

    def clean_destinatarios(self):
        lista = [d.strip() for d in (self.cleaned_data.get("destinatarios") or "").replace(";", ",").split(",") if d.strip()]
        for d in lista:
            forms.EmailField().clean(d)
        return ", ".join(lista)

    def clean_clave(self):
        clave = "".join((self.cleaned_data.get("clave") or "").split())
        if clave and len(clave) != 16:
            raise forms.ValidationError("La contraseña de aplicación de Gmail tiene 16 letras.")
        return clave


@solo_dueno
def config(request):
    cfg = ConfigCuadre.cargar()
    if request.method == "POST" and request.POST.get("accion") == "prueba":
        ConfigCuadre.objects.filter(pk=cfg.pk).update(prueba_pedida=True, prueba_resultado="")
        messages.info(request, "Prueba pedida: llega en unos segundos. Recarga esta página para ver el resultado.")
        return redirect("cuadre:config")
    form = CuadreForm(request.POST or None, instance=cfg)
    if request.method == "POST" and form.is_valid():
        form.save()
        if form.cleaned_data["clave"]:
            secreto.guardar_pendiente(form.cleaned_data["clave"])
        messages.info(request, "Cuadre por correo guardado.")
        return redirect("cuadre:config")
    return render(request, "cuadre/config.html", {"form": form, "cfg": cfg})
