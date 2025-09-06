from django.db import models
from datetime import date
from decimal import Decimal
from django.db.models import Sum
from django.core.exceptions import ValidationError
from dateutil.relativedelta import relativedelta  # pip install python-dateutil
from django.db.models.signals import post_save
from django.dispatch import receiver


class Cliente(models.Model):
    nombre = models.CharField(max_length=120)
    documento = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    whatsapp = models.CharField(
        max_length=32,
        help_text="Con código de país. Ej: 5493434123456 (sin '+')",
    )
    direccion = models.CharField(max_length=200, blank=True)
    notas = models.TextField(blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.nombre} ({self.whatsapp})"


class Inmueble(models.Model):
    TIPO_CHOICES = [
        ("TERRENO", "Terreno"),
        ("CASA", "Casa"),
        ("DEPTO", "Departamento"),
        ("OTRO", "Otro"),
    ]
    ESTADO_CHOICES = [
        ("DISPONIBLE", "Disponible"),
        ("RESERVADO", "Reservado"),
        ("VENDIDO", "Vendido"),
        ("ALQUILADO", "Alquilado"),
    ]

    codigo = models.CharField(max_length=50, unique=True)
    tipo = models.CharField(max_length=10, choices=TIPO_CHOICES)
    direccion = models.CharField(max_length=200)
    metros2 = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    estado = models.CharField(max_length=12, choices=ESTADO_CHOICES, default="DISPONIBLE")
    precio_base = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    notas = models.TextField(blank=True)

    def __str__(self):
        return f"{self.codigo} - {self.direccion}"


class Operacion(models.Model):
    TIPO_OPC = [("VENTA", "Venta"), ("ALQUILER", "Alquiler")]

    tipo = models.CharField(max_length=10, choices=TIPO_OPC)
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name="operaciones")
    inmueble = models.ForeignKey(Inmueble, on_delete=models.PROTECT, related_name="operaciones")
    fecha_inicio = models.DateField(default=date.today)

    # Venta
    precio_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    deposito = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # Alquiler
    canon_mensual = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    cuotas_totales = models.PositiveIntegerField(
        default=0, help_text="Para venta: total de cuotas. Para alquiler: meses (p.ej. 24)."
    )
    dia_vencimiento = models.PositiveIntegerField(default=10, help_text="Día del mes (1–28)")

    genera_interes_mora = models.BooleanField(default=True)
    porcentaje_mora_mensual = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    creado = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_tipo_display()} #{self.id} - {self.inmueble.codigo} - {self.cliente.nombre}"

    # ---- PROPIEDADES DE TOTALES ----
    @property
    def monto_total(self) -> Decimal:
        """
        Total 'teórico' de la operación:
        - Venta: precio_total
        - Alquiler: canon_mensual * cuotas_totales
        """
        if self.tipo == "VENTA":
            return self.precio_total or Decimal("0")
        # ALQUILER
        meses = self.cuotas_totales or 0
        return (self.canon_mensual or Decimal("0")) * Decimal(meses)

    @property
    def total_entregas(self) -> Decimal:
        return self.pagos_operacion.aggregate(t=Sum('importe'))['t'] or Decimal('0')

    @property
    def total_cuotas_pagadas(self) -> Decimal:
        # suma de pagos asociados a cuotas de esta operación
        from .models import Pago  # evita import circular en import-time
        return Pago.objects.filter(cuota__operacion=self) \
                           .aggregate(t=Sum('importe'))['t'] or Decimal('0')

    @property
    def total_pagado(self) -> Decimal:
        return (self.total_entregas or Decimal('0')) + (self.total_cuotas_pagadas or Decimal('0'))

    @property
    def saldo(self) -> Decimal:
        return (self.monto_total or Decimal('0')) - (self.total_pagado or Decimal('0'))

    # ---- GENERADOR DE CUOTAS ----
    def generar_cuotas(self):
        """
        Genera cuotas mensuales según tipo:
        - Venta: (precio_total - deposito) / cuotas_totales
        - Alquiler: canon_mensual por 'cuotas_totales' meses (o 24 si es 0)
        """
        # seguridad día entre 1 y 28
        dia = max(1, min(self.dia_vencimiento, 28))

        if self.tipo == "VENTA":
            if self.cuotas_totales <= 0:
                return
            monto = (self.precio_total - self.deposito) / self.cuotas_totales
            base = self.fecha_inicio
            for n in range(1, self.cuotas_totales + 1):
                venc = date(base.year, base.month, 1) + relativedelta(months=n - 1)
                venc = venc.replace(day=dia)
                Cuota.objects.get_or_create(
                    operacion=self, numero=n,
                    defaults={"monto": monto, "vencimiento": venc}
                )
        else:  # ALQUILER
            meses = self.cuotas_totales or 24
            base = self.fecha_inicio
            for n in range(1, meses + 1):
                venc = date(base.year, base.month, 1) + relativedelta(months=n - 1)
                venc = venc.replace(day=dia)
                Cuota.objects.get_or_create(
                    operacion=self, numero=n,
                    defaults={"monto": self.canon_mensual, "vencimiento": venc}
                )


class Cuota(models.Model):
    ESTADO = [("PENDIENTE", "Pendiente"), ("PAGADA", "Pagada"), ("VENCIDA", "Vencida")]

    # usamos related_name="cuota_set" para que coincida con las vistas (op.cuota_set)
    operacion = models.ForeignKey(Operacion, on_delete=models.CASCADE, related_name="cuota_set")
    numero = models.PositiveIntegerField()
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    estado = models.CharField(max_length=20, default="PENDIENTE")  # PENDIENTE / VENCIDA / PAGADA
    fecha_pago = models.DateField(null=True, blank=True)
    monto_pagado = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    vencimiento = models.DateField()

    class Meta:
        unique_together = ("operacion", "numero")
        ordering = ["vencimiento"]

    def __str__(self):
        return f"Op {self.operacion_id} - Cuota {self.numero} - {self.estado}"


class Pago(models.Model):
    operacion = models.ForeignKey(
        Operacion, on_delete=models.PROTECT, null=True, blank=True,
        related_name="pagos_operacion"
    )
    cuota = models.ForeignKey(
        Cuota, on_delete=models.PROTECT, null=True, blank=True,
        related_name="pagos"
    )

    fecha = models.DateField(default=date.today)
    importe = models.DecimalField(max_digits=12, decimal_places=2)
    metodo = models.CharField(max_length=30, default="EFECTIVO")
    referencia = models.CharField(max_length=120, blank=True)  # ej: "ENTREGA", "MP-1234"

    def clean(self):
        # Debe apuntar a UNO solo (operacion XOR cuota)
        if bool(self.operacion) == bool(self.cuota):
            raise ValidationError("El pago debe asociarse a una Operación OR a una Cuota (solo una).")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

        # Si el pago es de CUOTA, actualizar su estado
        if self.cuota:
            total = self.cuota.pagos.aggregate(t=Sum('importe'))['t'] or Decimal('0')
            if total >= self.cuota.monto:
                self.cuota.estado = "PAGADA"
                self.cuota.fecha_pago = self.fecha
                self.cuota.monto_pagado = total
                self.cuota.save(update_fields=["estado", "fecha_pago", "monto_pagado"])

    def __str__(self):
        if self.cuota:
            return f"Pago {self.id} → Cuota #{self.cuota.numero} (Op {self.cuota.operacion_id}) ${self.importe}"
        return f"Pago {self.id} → Operación {self.operacion_id} (ENTREGA) ${self.importe}"

@receiver(post_save, sender=Operacion)
def autogen_cuotas_y_deposito(sender, instance: Operacion, created, **kwargs):
    # 1) Si es nueva y no tiene cuotas, generarlas
    if created and instance.cuota_set.count() == 0:
        instance.generar_cuotas()

    # 2) Si tiene depósito inicial (>0), registrar automáticamente como ENTREGA
    if created and (instance.deposito or 0) > 0:
        # Evitar duplicados si regrabas
        ya_existe = instance.pagos_operacion.filter(referencia="DEPOSITO INICIAL AUTO").exists()
        if not ya_existe:
            Pago.objects.create(
                operacion=instance,
                cuota=None,
                fecha=instance.fecha_inicio,
                importe=instance.deposito,
                metodo="EFECTIVO",
                referencia="DEPOSITO INICIAL AUTO",
            )

class Mensaje(models.Model):
    CANAL = [("WHATSAPP", "WhatsApp")]
    TIPO = [
        ("AVISO_PREVIO", "Aviso previo"),
        ("VENCIDA", "Vencida"),
        ("CONFIRMACION", "Confirmación de pago"),
    ]
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE)
    cuota = models.ForeignKey(Cuota, on_delete=models.SET_NULL, null=True, blank=True)
    canal = models.CharField(max_length=10, choices=CANAL, default="WHATSAPP")
    tipo = models.CharField(max_length=14, choices=TIPO)
    contenido = models.TextField()
    enviado_ok = models.BooleanField(default=False)
    respuesta_api = models.TextField(blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_tipo_display()} → {self.cliente.nombre}"
# --- AUTOGENERAR CUOTAS y PAGO DE DEPÓSITO AL CREAR LA OPERACIÓN ---
from django.db.models.signals import post_save
from django.dispatch import receiver

@receiver(post_save, sender=Operacion)
def autogen_cuotas_y_deposito(sender, instance: Operacion, created, **kwargs):
    # 1) Generar cuotas al crear
    if created and instance.cuota_set.count() == 0:
        instance.generar_cuotas()

    # 2) Registrar el depósito como entrega
    if created and (instance.deposito or 0) > 0:
        ya_existe = instance.pagos_operacion.filter(referencia="DEPOSITO INICIAL AUTO").exists()
        if not ya_existe:
            Pago.objects.create(
                operacion=instance,
                cuota=None,
                fecha=instance.fecha_inicio,
                importe=instance.deposito,
                metodo="EFECTIVO",
                referencia="DEPOSITO INICIAL AUTO",
            )