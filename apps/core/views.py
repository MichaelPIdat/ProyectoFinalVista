from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.db.models import Prefetch
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .models import Mesa, Reserva

ESTADOS_RESERVA = {"Pendiente", "Confirmada", "Atendida", "Cancelada"}
ESTADOS_MESA = {"Disponible", "No disponible"}
HORARIOS_TURNOS = ["17:00", "18:00", "19:00", "20:00", "21:00", "22:00"]


def _es_admin(user):
    return user.is_authenticated and user.is_superuser


def _es_mesero(user):
    return user.is_authenticated and user.groups.filter(name__iexact="Mesero").exists()


def _es_supervisor(user):
    return user.is_authenticated and (
        user.is_superuser or user.groups.filter(name__iexact="Supervisor").exists()
    )


def _puede_operar(user):
    return _es_mesero(user) or _es_supervisor(user)


def _generar_codigo_reserva():
    siguiente_num = Reserva.objects.count() + 1
    codigo = f"R-{siguiente_num:03d}"
    while Reserva.objects.filter(codigo=codigo).exists():
        siguiente_num += 1
        codigo = f"R-{siguiente_num:03d}"
    return codigo


def _sincronizar_estado_mesa(mesa):
    """Marca la mesa como No disponible si tiene reservas activas."""
    if not mesa:
        return

    tiene_reserva_activa = mesa.reservas.filter(
        estado__in=["Pendiente", "Confirmada", "Atendida"]
    ).exists()

    mesa.estado = "No disponible" if tiene_reserva_activa else "Disponible"
    mesa.save(update_fields=["estado"])


def _obtener_mesas_con_reservas(fecha_referencia=None):
    reservas_activas_qs = (
        Reserva.objects.exclude(estado="Cancelada")
        .order_by("fecha", "hora")
    )
    mesas = list(
        Mesa.objects.prefetch_related(
            Prefetch("reservas", queryset=reservas_activas_qs, to_attr="reservas_activas")
        ).order_by("ubicacion", "numero")
    )

    if fecha_referencia is not None:
        for mesa in mesas:
            horas_en_fecha = {
                r.hora.strftime("%H:%M")
                for r in mesa.reservas_activas
                if r.fecha == fecha_referencia
            }
            mesa.disponible_en_fecha = len(horas_en_fecha) < len(HORARIOS_TURNOS)
            mesa.turnos_ocupados_fecha = sorted(horas_en_fecha)

    return mesas


def home(request):
    """Página informativa del restaurante."""
    return render(request, "pages/home.html")


def portal_cliente(request):
    fecha_hoy = timezone.localdate()
    fecha_str = fecha_hoy.isoformat()

    if request.method == "POST":
        cliente = request.POST.get("cliente", "").strip()
        telefono = request.POST.get("telefono", "").strip()
        fecha = request.POST.get("fecha", "").strip()
        hora = request.POST.get("hora", "").strip()
        personas = 2
        mesa_id = request.POST.get("mesa_id") or None
        solicitud = request.POST.get("solicitud", "").strip() or "Ninguna"

        mesa_obj = Mesa.objects.filter(pk=mesa_id).first() if mesa_id else None

        if cliente and telefono and fecha and hora:
            if mesa_obj and Reserva.objects.filter(
                mesa=mesa_obj,
                fecha=fecha,
                hora=hora,
            ).exclude(estado="Cancelada").exists():
                messages.error(
                    request,
                    f"La {mesa_obj.numero} ya tiene una reserva registrada el {fecha} a las {hora}.",
                )
                return redirect("reservar_cliente")

            codigo = _generar_codigo_reserva()
            Reserva.objects.create(
                codigo=codigo,
                cliente=cliente,
                telefono=telefono,
                fecha=fecha,
                hora=hora,
                personas=personas,
                mesa=mesa_obj,
                estado="Pendiente",
                solicitud=solicitud,
            )
            _sincronizar_estado_mesa(mesa_obj)
            detalle_mesa = f" en {mesa_obj.numero}" if mesa_obj else ""
            messages.success(
                request,
                f"Reserva{detalle_mesa} registrada con éxito. Tu código es {codigo}.",
            )
            return redirect("reservar_cliente")

    mesas_salon = _obtener_mesas_con_reservas(fecha_referencia=fecha_hoy)
    mesas_libres_hoy = sum(1 for m in mesas_salon if m.disponible_en_fecha)

    contexto = {
        "mesas_libres": mesas_libres_hoy,
        "mesas_salon": mesas_salon,
        "fecha_hoy": fecha_str,
    }
    return render(request, "pages/portal_cliente.html", contexto)


@login_required
def inicio(request):
    if not _puede_operar(request.user):
        messages.error(request, "Tu usuario no tiene un rol asignado (Mesero o Supervisor).")
        return redirect("portal_cliente")

    puede_ver_mesas = _es_supervisor(request.user)
    rol_label = "Supervisor" if puede_ver_mesas else "Mesero"

    contexto = {
        "reservas_hoy": Reserva.objects.count(),
        "mesas_disponibles": Mesa.objects.filter(estado="Disponible").count(),
        "solicitudes_pendientes": Reserva.objects.exclude(solicitud__iexact="Ninguna")
        .exclude(solicitud="")
        .count(),
        "es_admin": _es_admin(request.user),
        "es_supervisor": puede_ver_mesas,
        "rol_label": rol_label,
        "mesas_salon": _obtener_mesas_con_reservas(),
    }
    return render(request, "pages/home.html", contexto)


@login_required
def reservas(request):
    if not _puede_operar(request.user):
        return redirect("reservar_cliente")

    mesas_lista = Mesa.objects.order_by("numero")
    puede_ver_mesas = _es_supervisor(request.user)

    if request.method == "POST":
        cliente = request.POST.get("cliente", "").strip()
        telefono = request.POST.get("telefono", "").strip()
        fecha = request.POST.get("fecha", "").strip()
        hora = request.POST.get("hora", "").strip()
        personas = int(request.POST.get("personas", 1) or 1)
        mesa_id = request.POST.get("mesa_id") or None
        estado = request.POST.get("estado", "Confirmada")
        if estado not in ESTADOS_RESERVA:
            estado = "Pendiente"
        solicitud = request.POST.get("solicitud", "").strip() or "Ninguna"

        mesa_obj = Mesa.objects.filter(pk=mesa_id).first() if mesa_id else None

        if cliente and telefono and fecha and hora:
            codigo = _generar_codigo_reserva()
            Reserva.objects.create(
                codigo=codigo,
                cliente=cliente,
                telefono=telefono,
                fecha=fecha,
                hora=hora,
                personas=personas,
                mesa=mesa_obj,
                estado=estado,
                solicitud=solicitud,
            )
            _sincronizar_estado_mesa(mesa_obj)
            messages.success(request, f"Reserva {codigo} registrada correctamente.")
            return redirect("reservas")

    lista_reservas = Reserva.objects.select_related("mesa").all()
    return render(
        request,
        "pages/reservas.html",
        {
            "reservas": lista_reservas,
            "mesas": mesas_lista,
            "es_admin": _es_admin(request.user),
            "es_supervisor": puede_ver_mesas,
        },
    )


@login_required
def cambiar_estado_reserva(request, reserva_id):
    if not _puede_operar(request.user):
        return redirect("reservar_cliente")

    if request.method == "POST":
        reserva = get_object_or_404(Reserva, pk=reserva_id)
        mesa_anterior = reserva.mesa
        nuevo_estado = request.POST.get("estado")
        mesa_id = request.POST.get("mesa_id")

        if nuevo_estado in ESTADOS_RESERVA:
            reserva.estado = nuevo_estado
        if mesa_id is not None:
            reserva.mesa = Mesa.objects.filter(pk=mesa_id).first() if mesa_id else None

        reserva.save()

        _sincronizar_estado_mesa(reserva.mesa)
        if mesa_anterior and mesa_anterior != reserva.mesa:
            _sincronizar_estado_mesa(mesa_anterior)

        messages.success(request, f"Reserva {reserva.codigo} actualizada a {reserva.estado}.")
    return redirect("reservas")


@login_required
def editar_reserva(request, reserva_id):
    if not _puede_operar(request.user):
        return redirect("reservar_cliente")

    reserva = get_object_or_404(Reserva, pk=reserva_id)
    mesas_lista = Mesa.objects.order_by("numero")
    puede_ver_mesas = _es_supervisor(request.user)

    if request.method == "POST":
        mesa_anterior = reserva.mesa
        cliente = request.POST.get("cliente", "").strip()
        telefono = request.POST.get("telefono", "").strip()
        fecha = request.POST.get("fecha", "").strip()
        hora = request.POST.get("hora", "").strip()
        personas = int(request.POST.get("personas", 1) or 1)
        mesa_id = request.POST.get("mesa_id") or None
        estado = request.POST.get("estado", reserva.estado)
        solicitud = request.POST.get("solicitud", "").strip() or "Ninguna"

        if cliente and telefono and fecha and hora:
            reserva.cliente = cliente
            reserva.telefono = telefono
            reserva.fecha = fecha
            reserva.hora = hora
            reserva.personas = max(1, personas)
            reserva.mesa = Mesa.objects.filter(pk=mesa_id).first() if mesa_id else None
            if estado in ESTADOS_RESERVA:
                reserva.estado = estado
            reserva.solicitud = solicitud
            reserva.save()

            _sincronizar_estado_mesa(reserva.mesa)
            if mesa_anterior and mesa_anterior != reserva.mesa:
                _sincronizar_estado_mesa(mesa_anterior)

            messages.success(request, f"Reserva {reserva.codigo} editada correctamente.")
            return redirect("reservas")
        else:
            messages.error(request, "Completa cliente, teléfono, fecha y hora.")

    return render(
        request,
        "pages/editar_reserva.html",
        {
            "reserva": reserva,
            "mesas": mesas_lista,
            "estados_reserva": ["Pendiente", "Confirmada", "Atendida", "Cancelada"],
            "es_admin": _es_admin(request.user),
            "es_supervisor": puede_ver_mesas,
        },
    )


@login_required
def eliminar_reserva(request, reserva_id):
    if not _puede_operar(request.user):
        return redirect("reservar_cliente")

    if request.method == "POST":
        reserva = get_object_or_404(Reserva, pk=reserva_id)
        mesa_asignada = reserva.mesa
        codigo = reserva.codigo
        reserva.delete()
        _sincronizar_estado_mesa(mesa_asignada)
        messages.success(request, f"Reserva {codigo} eliminada.")
    return redirect("reservas")


@login_required
def mesas(request):
    if not _puede_operar(request.user):
        return redirect("reservar_cliente")

    if not _es_supervisor(request.user):
        messages.error(request, "Solo el Supervisor puede gestionar mesas.")
        return redirect("reservas")

    if request.method == "POST":
        numero = request.POST.get("numero", "").strip()
        capacidad = max(1, int(request.POST.get("capacidad", 2) or 2))
        ubicacion = request.POST.get("ubicacion", "").strip()

        if numero and ubicacion:
            _, creada = Mesa.objects.get_or_create(
                numero=numero,
                defaults={"capacidad": capacidad, "ubicacion": ubicacion, "estado": "Disponible"},
            )
            if creada:
                messages.success(request, f"{numero} agregada correctamente.")
            else:
                messages.warning(request, f"Ya existe una mesa llamada '{numero}'.")
            return redirect("mesas")

    lista_mesas = Mesa.objects.order_by("numero")
    return render(
        request,
        "pages/mesas.html",
        {
            "mesas": lista_mesas,
            "es_admin": True,
            "es_supervisor": True,
        },
    )


@login_required
def editar_mesa(request, mesa_id):
    if not _puede_operar(request.user):
        return redirect("reservar_cliente")

    if not _es_supervisor(request.user):
        messages.error(request, "Solo el Supervisor puede editar mesas.")
        return redirect("reservas")

    mesa = get_object_or_404(Mesa, pk=mesa_id)

    if request.method == "POST":
        numero = request.POST.get("numero", "").strip()
        ubicacion = request.POST.get("ubicacion", "").strip()
        estado = request.POST.get("estado", mesa.estado).strip()
        try:
            capacidad = int(request.POST.get("capacidad", mesa.capacidad))
        except (TypeError, ValueError):
            capacidad = mesa.capacidad

        if numero and ubicacion and capacidad >= 1:
            mesa.numero = numero
            mesa.capacidad = capacidad
            mesa.ubicacion = ubicacion
            if estado in ESTADOS_MESA:
                mesa.estado = estado
            try:
                mesa.save()
                messages.success(request, f"{mesa.numero} actualizada correctamente.")
                return redirect("mesas")
            except IntegrityError:
                messages.error(request, f"Ya existe otra mesa con el nombre '{numero}'.")
        else:
            messages.error(request, "Completa número, ubicación y una capacidad válida (mínimo 1).")

    return render(
        request,
        "pages/editar_mesa.html",
        {
            "mesa": mesa,
            "es_admin": True,
            "es_supervisor": True,
        },
    )


@login_required
def eliminar_mesa(request, mesa_id):
    if not _puede_operar(request.user):
        return redirect("reservar_cliente")

    if not _es_supervisor(request.user):
        messages.error(request, "Solo el Supervisor puede eliminar mesas.")
        return redirect("reservas")

    if request.method == "POST":
        mesa = get_object_or_404(Mesa, pk=mesa_id)
        nombre = mesa.numero
        try:
            mesa.delete()
            messages.success(request, f"{nombre} eliminada correctamente.")
        except ProtectedError:
            messages.error(
                request,
                f"No se puede eliminar {nombre} porque tiene reservas asociadas.",
            )
    return redirect("mesas")


@login_required
def cambiar_estado_mesa(request, mesa_id):
    if not _puede_operar(request.user):
        return redirect("reservar_cliente")

    if not _es_supervisor(request.user):
        messages.error(request, "Solo el Supervisor puede cambiar el estado de las mesas.")
        return redirect("reservas")

    if request.method == "POST":
        mesa = get_object_or_404(Mesa, pk=mesa_id)
        nuevo_estado = request.POST.get("estado")
        if nuevo_estado in ESTADOS_MESA:
            mesa.estado = nuevo_estado
            mesa.save(update_fields=["estado"])
            messages.success(request, f"{mesa.numero} marcada como {mesa.estado}.")
    return redirect("mesas")