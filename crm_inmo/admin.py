from django.contrib import admin
from .models import Cliente, Inmueble, Operacion, Cuota, Pago, Mensaje

@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("nombre", "whatsapp", "email", "creado")
    search_fields = ("nombre", "documento", "whatsapp", "email")
    list_filter = ("creado",)

@admin.register(Inmueble)
class InmuebleAdmin(admin.ModelAdmin):
    list_display = ("codigo", "tipo", "direccion", "estado", "precio_base")
    list_filter = ("tipo", "estado")
    search_fields = ("codigo", "direccion")

class CuotaInline(admin.TabularInline):
    model = Cuota
    extra = 0
    readonly_fields = ("numero", "monto", "vencimiento", "estado", "fecha_pago", "monto_pagado")

@admin.register(Operacion)
class OperacionAdmin(admin.ModelAdmin):
    list_display = ("id", "tipo", "cliente", "inmueble", "fecha_inicio", "cuotas_totales", "dia_vencimiento")
    list_filter = ("tipo", "fecha_inicio")
    search_fields = ("cliente__nombre", "inmueble__codigo")
    inlines = [CuotaInline]
    actions = ["generar_cuotas_action"]

    def generar_cuotas_action(self, request, queryset):
        count = 0
        for op in queryset:
            op.generar_cuotas()
            count += 1
        self.message_user(request, f"Cuotas generadas/actualizadas para {count} operación(es).")

@admin.register(Cuota)
class CuotaAdmin(admin.ModelAdmin):
    list_display = ("operacion", "numero", "vencimiento", "monto", "estado", "fecha_pago")
    list_filter = ("estado", "vencimiento", "operacion__tipo")
    search_fields = ("operacion__cliente__nombre", "operacion__inmueble__codigo")
    date_hierarchy = "vencimiento"

@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "importe", "metodo", "referencia", "operacion", "cuota")
    list_filter = ("fecha", "metodo")
    search_fields = ("referencia", "operacion__cliente__nombre", "cuota__operacion__cliente__nombre")
    autocomplete_fields = ("operacion", "cuota")
    ordering = ("-fecha",)

@admin.register(Mensaje)
class MensajeAdmin(admin.ModelAdmin):
    list_display = ("tipo", "cliente", "cuota", "enviado_ok", "creado")
    list_filter = ("tipo", "enviado_ok", "creado")
    search_fields = ("cliente__nombre", "contenido")
