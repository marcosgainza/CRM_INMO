# crm_inmo/views.py
from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .models import Cliente, Operacion, Cuota, Pago

# Import opcional de Inmueble (si existe)
try:
    from .models import Inmueble  # si no existe, el except pone total_inmuebles=0
    _TIENE_INMUEBLE = True
except Exception:
    _TIENE_INMUEBLE = False


# ---------------------------
# PANEL / DASHBOARD (para tu template)
# ---------------------------
def dashboard(request):
    hoy = date.today()
    primer_dia_mes = hoy.replace(day=1)

    # --- KPIs básicos ---
    total_clientes = Cliente.objects.count()
    total_inmuebles = Inmueble.objects.count() if _TIENE_INMUEBLE else 0

    total_op = Operacion.objects.count()
    # Ajustá si tus choices/valores son distintos:
    total_venta = Operacion.objects.filter(tipo__iexact='VENTA').count()
    total_alquiler = Operacion.objects.filter(tipo__iexact='ALQUILER').count()

    # --- Estado de cuotas ---
    cuotas_pend = Cuota.objects.filter(estado='PENDIENTE').count()
    cuotas_venc = Cuota.objects.filter(estado='VENCIDA').count()
    cuotas_pag = Cuota.objects.filter(estado='PAGADA').count()

    # --- A cobrar este mes (cuotas del mes NO pagadas completamente) ---
    # Tu template usa campos: c.vencimiento, c.monto, c.monto_pagado
    # Si no tenés monto_pagado, avisá y lo cambio para calcular por pagos.
    inicio_mes = primer_dia_mes
    fin_mes = (primer_dia_mes + timedelta(days=32)).replace(day=1)

    cuotas_mes = Cuota.objects.filter(
        vencimiento__gte=inicio_mes,
        vencimiento__lt=fin_mes
    ).exclude(estado='PAGADA')

    a_cobrar_mes = Decimal('0')
    for c in cuotas_mes:
        monto = getattr(c, 'monto', Decimal('0')) or Decimal('0')
        pagado = getattr(c, 'monto_pagado', Decimal('0')) or Decimal('0')
        a_cobrar_mes += (monto - pagado)

    # --- Vencido total (monto - pagado de cuotas vencidas) ---
    vencidas_qs = Cuota.objects.filter(estado='VENCIDA')
    vencido_total = Decimal('0')
    for c in vencidas_qs:
        monto = getattr(c, 'monto', Decimal('0')) or Decimal('0')
        pagado = getattr(c, 'monto_pagado', Decimal('0')) or Decimal('0')
        vencido_total += (monto - pagado)

    # --- Pagos del mes ---
    cobrado_mes = Pago.objects.filter(fecha__gte=primer_dia_mes) \
        .aggregate(t=Sum('importe'))['t'] or Decimal('0')

    cuotas_cobradas_mes = Pago.objects.filter(
        fecha__gte=primer_dia_mes,
        cuota__isnull=False
    ).aggregate(t=Sum('importe'))['t'] or Decimal('0')

    entregas_mes = Pago.objects.filter(
        fecha__gte=primer_dia_mes,
        cuota__isnull=True
    ).aggregate(t=Sum('importe'))['t'] or Decimal('0')

    # --- Próximas por vencer (filtro ?dias=7/15) ---
    try:
        dias = int(request.GET.get('dias') or 0)
    except ValueError:
        dias = 0

    if dias > 0:
        hasta = hoy + timedelta(days=dias)
        filtro_activo = f"Próximas {dias} días"
    else:
        hasta = hoy + timedelta(days=30)
        filtro_activo = "Todas las próximas"

    proximas = Cuota.objects.filter(
        estado__in=['PENDIENTE', 'VENCIDA'],
        vencimiento__gte=hoy,
        vencimiento__lte=hasta
    ).select_related('operacion', 'operacion__cliente', 'operacion__inmueble') \
     .order_by('vencimiento', 'operacion_id', 'numero')[:50]

    # --- Últimas pagadas (usa fecha_pago/monto_pagado) ---
    ultimas_pagadas = Cuota.objects.filter(estado='PAGADA') \
        .select_related('operacion', 'operacion__cliente') \
        .order_by('-fecha_pago', '-id')[:20]
    
    ultima_op = Operacion.objects.order_by('-id').first()

    ctx = {
        # KPIs
        'total_clientes': total_clientes,
        'total_inmuebles': total_inmuebles,
        'total_op': total_op,
        'total_venta': total_venta,
        'total_alquiler': total_alquiler,

        # Cuotas
        'cuotas_pend': cuotas_pend,
        'cuotas_venc': cuotas_venc,
        'cuotas_pag': cuotas_pag,

        # Dinero
        'a_cobrar_mes': a_cobrar_mes,
        'vencido_total': vencido_total,
        'entregas_mes': entregas_mes,
        'cobrado_mes': cobrado_mes,
        'cuotas_cobradas_mes': cuotas_cobradas_mes,

        # Listas
        'filtro_activo': filtro_activo,
        'proximas': proximas,
        'ultimas_pagadas': ultimas_pagadas,
        'ultima_op': ultima_op,
    }
    return render(request, 'dashboard.html', ctx)


# --------------------------------------------
# MARCAR UNA CUOTA COMO PAGADA (y crear Pago)
# --------------------------------------------
def marcar_cuota_pagada(request, cuota_id):
    cuota = get_object_or_404(Cuota, pk=cuota_id)

    ya_pagado = cuota.pagos.aggregate(t=Sum('importe'))['t'] or Decimal('0')
    monto = getattr(cuota, 'monto', Decimal('0')) or Decimal('0')
    faltante = monto - ya_pagado
    if faltante < 0:
        faltante = Decimal('0')

    if faltante > 0:
        Pago.objects.create(
            cuota=cuota,
            operacion=None,
            fecha=date.today(),
            importe=faltante,
            metodo="EFECTIVO",
            referencia="AUTO: marcar_cuota_pagada",
        )

    total_pagado = cuota.pagos.aggregate(t=Sum('importe'))['t'] or Decimal('0')
    cuota.monto_pagado = total_pagado
    cuota.estado = "PAGADA"
    cuota.fecha_pago = date.today()
    cuota.save(update_fields=["monto_pagado", "estado", "fecha_pago"])

    messages.success(request, f"Cuota #{cuota.numero} marcada como pagada.")
    if cuota.operacion_id:
        return redirect("operacion_detalle", op_id=cuota.operacion_id)
    return redirect("dashboard")


# ---------------------------------
# DETALLE DE UNA OPERACIÓN
# ---------------------------------
def operacion_detalle(request, op_id):
    op = get_object_or_404(Operacion, pk=op_id)

    cuotas = op.cuota_set.order_by("numero")
    pagos_entrega = op.pagos_operacion.order_by("-fecha", "-id")
    pagos_cuotas = Pago.objects.filter(cuota__operacion=op) \
                               .select_related("cuota") \
                               .order_by("-fecha", "-id")

    total_entregas = op.pagos_operacion.aggregate(t=Sum('importe'))['t'] or Decimal('0')
    total_cuotas_pagadas = Pago.objects.filter(cuota__operacion=op) \
                                       .aggregate(t=Sum('importe'))['t'] or Decimal('0')
    total_pagado = total_entregas + total_cuotas_pagadas
    monto_total = getattr(op, "monto_total", Decimal('0')) or Decimal('0')
    saldo = monto_total - total_pagado

    ctx = {
        "op": op,
        "cuotas": cuotas,
        "pagos_entrega": pagos_entrega,
        "pagos_cuotas": pagos_cuotas,
        "total_entregas": total_entregas,
        "total_cuotas_pagadas": total_cuotas_pagadas,
        "total_pagado": total_pagado,
        "saldo": saldo,
        "monto_total": monto_total,
    }
    return render(request, "operacion_detalle.html", ctx)


# ---------------------------------
# DETALLE DE UN CLIENTE
# ---------------------------------
def cliente_detalle(request, cliente_id):
    cliente = get_object_or_404(Cliente, pk=cliente_id)
    operaciones = Operacion.objects.filter(cliente=cliente).select_related("inmueble")

    filas = []
    total_monto = Decimal('0')
    total_pagado = Decimal('0')
    total_saldo = Decimal('0')

    for op in operaciones:
        total_entregas = op.pagos_operacion.aggregate(t=Sum('importe'))['t'] or Decimal('0')
        total_cuotas_pagadas = Pago.objects.filter(cuota__operacion=op) \
                                           .aggregate(t=Sum('importe'))['t'] or Decimal('0')
        pagado = total_entregas + total_cuotas_pagadas
        monto = getattr(op, "monto_total", Decimal('0')) or Decimal('0')
        saldo = monto - pagado

        filas.append({"op": op, "monto": monto, "pagado": pagado, "saldo": saldo})
        total_monto += monto
        total_pagado += pagado
        total_saldo += saldo

    pagos_recientes = Pago.objects.filter(operacion__cliente=cliente) \
                                  .order_by("-fecha", "-id")[:20]

    ctx = {
        "cliente": cliente,
        "filas": filas,
        "total_monto": total_monto,
        "total_pagado": total_pagado,
        "total_saldo": total_saldo,
        "pagos_recientes": pagos_recientes,
    }
    return render(request, "cliente_detalle.html", ctx)


# ---------------------------------
# EXPORTS CSV
# ---------------------------------
def exportar_operaciones_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename=operaciones.csv'
    w = __csv_writer(response)

    w.writerow(["Operacion", "Cliente", "Monto total", "Total entregas", "Total cuotas", "Total pagado", "Saldo"])

    for op in Operacion.objects.all().select_related("cliente"):
        total_ent = op.pagos_operacion.aggregate(t=Sum('importe'))['t'] or Decimal('0')
        total_cuot = Pago.objects.filter(cuota__operacion=op).aggregate(t=Sum('importe'))['t'] or Decimal('0')
        pagado = total_ent + total_cuot
        monto = getattr(op, "monto_total", Decimal('0')) or Decimal('0')
        saldo = monto - pagado
        w.writerow([op.id, str(op.cliente), monto, total_ent, total_cuot, pagado, saldo])

    return response


def exportar_cliente_csv(request, cliente_id):
    cliente = get_object_or_404(Cliente, pk=cliente_id)
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename=cliente_{cliente_id}.csv'
    w = __csv_writer(response)

    w.writerow(["Operacion", "Fecha", "Tipo", "Importe", "Cuota"])
    pagos = Pago.objects.filter(operacion__cliente=cliente).order_by("operacion_id", "fecha", "id")
    total = Decimal('0')
    for p in pagos:
        tipo = "CUOTA" if p.cuota_id else "ENTREGA"
        total += p.importe
        w.writerow([
            p.operacion_id or (p.cuota.operacion_id if p.cuota_id else ""),
            p.fecha, tipo, p.importe,
            (p.cuota.numero if p.cuota_id else "")
        ])

    w.writerow([])
    w.writerow(["", "", "TOTAL", total, ""])
    return response

from django.views.decorators.http import require_POST

@require_POST
def generar_cuotas_view(request, op_id):
    op = get_object_or_404(Operacion, pk=op_id)

    # Si ya tiene cuotas, no volvemos a generar (evita duplicados)
    if op.cuota_set.exists():
        messages.warning(
            request,
            "La operación ya tiene cuotas. Si querés regenerarlas, primero borrá las existentes desde el Admin."
        )
        return redirect('operacion_detalle', op_id=op.id)

    # Generar con tu método del modelo
    op.generar_cuotas()
    messages.success(request, "Cuotas generadas correctamente.")
    return redirect('operacion_detalle', op_id=op.id)
from django.views.decorators.http import require_POST

@require_POST
def agregar_entrega(request, op_id):
    op = get_object_or_404(Operacion, pk=op_id)
    try:
        importe = Decimal(request.POST.get('importe', '0'))
    except Exception:
        importe = Decimal('0')
    fecha = request.POST.get('fecha') or date.today().isoformat()
    metodo = (request.POST.get('metodo') or 'EFECTIVO').strip().upper()
    referencia = (request.POST.get('referencia') or 'ENTREGA').strip() or 'ENTREGA'

    if importe <= 0:
        messages.error(request, "El importe debe ser mayor a 0.")
        return redirect('operacion_detalle', op_id=op.id)

    Pago.objects.create(
        operacion=op, cuota=None, fecha=fecha,
        importe=importe, metodo=metodo, referencia=referencia
    )
    messages.success(request, "Entrega registrada.")
    return redirect('operacion_detalle', op_id=op.id)
@require_POST

def registrar_deposito_view(request, op_id):
    op = get_object_or_404(Operacion, pk=op_id)
    if (op.deposito or 0) <= 0:
        messages.warning(request, "La operación no tiene depósito cargado.")
        return redirect('operacion_detalle', op_id=op.id)
    if op.pagos_operacion.filter(referencia="DEPOSITO INICIAL AUTO").exists():
        messages.info(request, "El depósito ya fue registrado como entrega.")
        return redirect('operacion_detalle', op_id=op.id)

    Pago.objects.create(
        operacion=op, fecha=op.fecha_inicio, importe=op.deposito,
        metodo="EFECTIVO", referencia="DEPOSITO INICIAL AUTO"
    )
    messages.success(request, "Depósito registrado como entrega.")
    return redirect('operacion_detalle', op_id=op.id)


# Utils
def __csv_writer(response):
    import csv
    return csv.writer(response)
