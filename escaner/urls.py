from django.urls import path

from . import views

app_name = "escaner"
urlpatterns = [
    path("", views.pantalla, name="pantalla"),
    path("escanear/", views.escanear, name="escanear"),
    path("pagina/<int:pk>/quitar/", views.quitar, name="quitar"),
    path("<int:pk>/descartar/", views.descartar, name="descartar"),
    path("<int:pk>/cobrar/", views.cobrar, name="cobrar"),
    path("<int:pk>/descargar/", views.descargar, name="descargar"),
    path("<int:pk>/abrir/", views.abrir_carpeta, name="abrir"),
]
