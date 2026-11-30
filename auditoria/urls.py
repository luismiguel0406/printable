from django.urls import path

from . import views

app_name = "auditoria"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("revisar/", views.revisar, name="revisar"),
    path("<int:pk>/revisar/", views.revisar_una, name="revisar_una"),
    path("programa/<int:pk>/revisar/", views.revisar_programa, name="revisar_programa"),
]
