from django.db import models


class Mesa(models.Model):
    ESTADOS = [
        ("Disponible", "Disponible"),
        ("No disponible", "No disponible"),
    ]

    numero = models.CharField(max_length=30, unique=True)
    capacidad = models.PositiveIntegerField()
    ubicacion = models.CharField(max_length=80)
    estado = models.CharField(max_length=20, choices=ESTADOS, default="Disponible")

    def __str__(self):
        return f"{self.numero} ({self.capacidad} pers.)"


class Reserva(models.Model):
    ESTADOS = [
        ("Pendiente", "Pendiente"),
        ("Confirmada", "Confirmada"),
        ("Atendida", "Atendida"),
        ("Cancelada", "Cancelada"),
    ]

    codigo = models.CharField(max_length=20, unique=True)
    cliente = models.CharField(max_length=120)
    telefono = models.CharField(max_length=30)
    fecha = models.DateField()
    hora = models.TimeField()
    personas = models.PositiveIntegerField()
    mesa = models.ForeignKey(
        Mesa,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reservas",
    )
    estado = models.CharField(max_length=20, choices=ESTADOS, default="Pendiente")
    solicitud = models.CharField(max_length=255, blank=True, default="Ninguna")

    class Meta:
        ordering = ["-fecha", "-hora"]

    def __str__(self):
        return f"{self.codigo} - {self.cliente}"