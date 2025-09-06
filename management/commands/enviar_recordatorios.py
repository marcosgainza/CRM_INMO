from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from crm_inmo.models import Cuota, Mensaje
from crm_inmo.utils_whatsapp import enviar_whatsapp


class Command(BaseCommand):
    help = "Envía recordatorios de cuotas por WhatsApp (previas y vencidas)."

    def handle(self, *args, **options):
        hoy = timezone.localdate()
        en_tres_dias = hoy + timedelta(days=3)

        # Aviso previo: cuotas pendientes que vencen en 3 días
        previas = Cuota.objects.filter(estado="PENDIENTE", vencimiento=en_tres_dias)
        for c in previas:
            txt = (
                f"Hola {c.operacion.cliente.nombre}, te recordamos que la cuota #{c.numero} "
                f"de tu {'alquiler' if c.operacion.tipo=='ALQUILER' else 'compra'} del inmueble "
                f"{c.operacion.inmueble.codigo} vence el {c.vencimiento:%d/%m/%Y}. "
                f"Importe: ${c.monto:,.2f}. Gracias — DyM Bienes Raíces."
            )
            resp = enviar_whatsapp(c.operacion.cliente.whatsapp, txt)
            Mensaje.objects.create(
                cliente=c.operacion.cliente, cuota=c, tipo="AVISO_PREVIO",
                contenido=txt, enviado_ok=("messages" in resp), respuesta_api=str(resp)
            )

        # Marcar como vencidas y avisar
        vencidas = Cuota.objects.filter(estado="PENDIENTE", vencimiento__lt=hoy)
        for c in vencidas:
            c.estado = "VENCIDA"
            c.save(update_fields=["estado"])
            txt = (
                f"Hola {c.operacion.cliente.nombre}, tu cuota #{c.numero} del inmueble "
                f"{c.operacion.inmueble.codigo} está vencida desde {c.vencimiento:%d/%m/%Y}. "
                "Si ya pagaste, ignorá este mensaje."
            )
            resp = enviar_whatsapp(c.operacion.cliente.whatsapp, txt)
            Mensaje.objects.create(
                cliente=c.operacion.cliente, cuota=c, tipo="VENCIDA",
                contenido=txt, enviado_ok=("messages" in resp), respuesta_api=str(resp)
            )

        self.stdout.write(self.style.SUCCESS("Recordatorios procesados."))
