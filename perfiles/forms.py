from django import forms

from impresora.models import Impresora

from .models import PerfilImpresion

USOS = {"color": "para color", "bn": "para B/N"}


class EditarPerfilForm(forms.ModelForm):
    class Meta:
        model = PerfilImpresion
        fields = ["nombre", "tipo_papel", "factor_calidad", "uso_sugerido"]

    def _impresora(self):
        return self.instance.impresora if self.instance.pk else self.cleaned_data.get("impresora")

    def clean_uso_sugerido(self):
        uso = self.cleaned_data["uso_sugerido"]
        impresora = self._impresora()
        if uso and impresora:
            otros = PerfilImpresion.objects.filter(impresora=impresora, uso_sugerido=uso)
            if self.instance.pk:
                otros = otros.exclude(pk=self.instance.pk)
            if otros.exists():
                raise forms.ValidationError(
                    f"«{otros.first()}» ya es el perfil {USOS[uso]} de esta impresora."
                )
        return uso


class NuevoPerfilForm(EditarPerfilForm):
    impresora = forms.ModelChoiceField(Impresora.objects.none(), label="Impresora", empty_label=None)
    field_order = ["nombre", "impresora", "tipo_papel", "factor_calidad", "uso_sugerido"]

    class Meta(EditarPerfilForm.Meta):
        fields = ["nombre", "tipo_papel", "factor_calidad", "uso_sugerido"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["impresora"].queryset = Impresora.disponibles()
        self.fields["impresora"].initial = Impresora.predeterminada_o_primera()


from django.core.validators import MaxValueValidator, MinValueValidator  # noqa: E402
from django.forms import BaseInlineFormSet, inlineformset_factory  # noqa: E402

from .models import PerfilImpresion, TramoPrecio  # noqa: E402


class TramoForm(forms.ModelForm):
    hasta = forms.IntegerField(label="Hasta (%)", validators=[MinValueValidator(1), MaxValueValidator(100)])
    precio = forms.DecimalField(label="Precio", min_value=0, max_digits=10, decimal_places=2)

    class Meta:
        model = TramoPrecio
        fields = ["nombre", "hasta", "precio"]


class BaseTramos(BaseInlineFormSet):
    def __init__(self, *args, tipo: str, **kwargs):
        self.tipo = tipo
        kwargs.setdefault("queryset", TramoPrecio.objects.filter(tipo=tipo))
        super().__init__(*args, prefix=tipo, **kwargs)

    def clean(self):
        super().clean()
        vistos = set()
        for f in self.forms:
            if not hasattr(f, "cleaned_data") or not f.cleaned_data or f.cleaned_data.get("DELETE"):
                continue
            hasta = f.cleaned_data.get("hasta")
            if hasta in vistos:
                raise forms.ValidationError("Dos tramos no pueden tener el mismo «hasta %».")
            vistos.add(hasta)

    def save(self, commit=True):
        for f in self.forms:
            f.instance.tipo = self.tipo
        return super().save(commit)


TramosFormSet = inlineformset_factory(
    PerfilImpresion, TramoPrecio, form=TramoForm, formset=BaseTramos, extra=2, can_delete=True
)


def tablas_de(perfil) -> list[str]:
    return ["negro", "color"] if perfil.color else ["negro"]
