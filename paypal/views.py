from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from config.permisos import solo_dueno
from cuadre import secreto

from .models import ConfigPayPal, TransaccionPayPal


class PayPalForm(forms.ModelForm):
    secret = forms.CharField(label="Secret", required=False, strip=True, max_length=300,
                             widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
                             help_text="Déjalo vacío para conservar el que ya está guardado.")

    class Meta:
        model = ConfigPayPal
        fields = ["client_id", "textos"]

    def clean_textos(self):
        chips = []
        for t in self.cleaned_data.get("textos", "").split(","):
            t = " ".join(t.split()).lower()[:40]
            if t and t not in chips:
                chips.append(t)
        if not chips:
            raise forms.ValidationError("Escribe al menos un nombre (por ejemplo pagostore).")
        return ",".join(chips[:10])

    def clean_client_id(self):
        return "".join(self.cleaned_data["client_id"].split())


@solo_dueno
def config(request):
    cfg = ConfigPayPal.cargar()
    if request.method == "POST" and request.POST.get("accion") == "prueba":
        ConfigPayPal.objects.filter(pk=cfg.pk).update(prueba_pedida=True, prueba_resultado="")
        messages.info(request, "Prueba pedida: en unos segundos Printable consulta PayPal. Recarga esta página para ver el resultado.")
        return redirect("paypal:config")
    form = PayPalForm(request.POST or None, instance=cfg)
    if request.method == "POST" and form.is_valid():
        form.save()
        if form.cleaned_data["secret"]:
            secreto.guardar_pendiente(form.cleaned_data["secret"], nombre="paypal")
        messages.info(request, "Conexión con PayPal guardada.")
        return redirect("paypal:config")
    return render(request, "paypal/config.html", {
        "form": form, "cfg": cfg, "chips": cfg.lista_textos(),
        "form_chips": [t for t in (form["textos"].value() or "").split(",") if t.strip()],
        "transacciones": TransaccionPayPal.objects.all()[:100],
        "pendiente": (secreto._pendiente("paypal")).exists(),
    })


@solo_dueno
@require_POST
def asignar(request, pk):
    tx = get_object_or_404(TransaccionPayPal, pk=pk)
    valor = request.POST.get("plataforma", "")
    if valor not in {"", *ConfigPayPal.cargar().lista_textos()}:
        messages.error(request, "Plataforma desconocida.")
        return redirect("paypal:config")
    TransaccionPayPal.objects.filter(pk=tx.pk).update(plataforma=valor, plataforma_manual=True)
    return redirect("paypal:config")
