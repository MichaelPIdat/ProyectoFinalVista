from django.urls import path
from . import views

urlpatterns = [
    path("", views.portal_cliente, name="portal_cliente"),
    path("reservar/", views.portal_cliente, name="reservar_cliente"),
    path("panel/", views.inicio, name="inicio"),
    path("reservas/", views.reservas, name="reservas"),
    path("reservas/<int:reserva_id>/estado/", views.cambiar_estado_reserva, name="cambiar_estado_reserva"),
    path("reservas/<int:reserva_id>/editar/", views.editar_reserva, name="editar_reserva"),
    path("reservas/<int:reserva_id>/eliminar/", views.eliminar_reserva, name="eliminar_reserva"),
    path("mesas/", views.mesas, name="mesas"),
    path("mesas/<int:mesa_id>/estado/", views.cambiar_estado_mesa, name="cambiar_estado_mesa"),
    path("mesas/<int:mesa_id>/editar/", views.editar_mesa, name="editar_mesa"),
    path("mesas/<int:mesa_id>/eliminar/", views.eliminar_mesa, name="eliminar_mesa"),
]