from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from config.permisos import solo_dueno

from .models import ImpresionFuera, PeriodoSinVigilancia, ProgramaFuera


def lista(request):
    from django.db.models import Sum
    from django.shortcuts import render

    pendientes = ImpresionFuera.objects.filter(revisado=False)
    return render(request, "auditoria/lista.html", {
        "pendientes": pendientes,
        "paginas": pendientes.aggregate(s=Sum("paginas"))["s"] or 0,
        "revisadas": ImpresionFuera.objects.filter(revisado=True)[:30],
        "periodos": PeriodoSinVigilancia.objects.all()[:20],
        "programas": ProgramaFuera.objects.filter(revisado=False),
        "programas_revisados": ProgramaFuera.objects.filter(revisado=True)[:20],
    })


@require_POST
@solo_dueno
def revisar(request):
    PeriodoSinVigilancia.objects.filter(revisado=False).update(revisado=True)
    ImpresionFuera.objects.filter(revisado=False).update(revisado=True)
    ProgramaFuera.objects.filter(revisado=False).update(revisado=True)
    return redirect("auditoria:lista")


@require_POST
@solo_dueno
def revisar_programa(request, pk):
    ProgramaFuera.objects.filter(pk=pk).update(revisado=True)
    return redirect("auditoria:lista")


@require_POST
@solo_dueno
def revisar_una(request, pk):
    ImpresionFuera.objects.filter(pk=pk).update(revisado=True)
    return redirect("auditoria:lista")
