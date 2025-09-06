import os
import json
import requests

WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")          # Permanent Access Token
WHATSAPP_PHONE_ID = os.getenv("WHATSAPP_PHONE_ID")    # Phone Number ID de la app
WSP_URL = f"https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_ID}/messages"


def enviar_whatsapp(numero_e164: str, texto: str) -> dict:
    """
    Envía un texto por WhatsApp Cloud API.
    numero_e164: '5493434123456' (sin '+')
    """
    if not (WHATSAPP_TOKEN and WHATSAPP_PHONE_ID):
        return {"error": "Faltan WHATSAPP_TOKEN o WHATSAPP_PHONE_ID en variables de entorno."}

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": f"+{numero_e164}",
        "type": "text",
        "text": {"preview_url": False, "body": texto},
    }
    r = requests.post(WSP_URL, headers=headers, data=json.dumps(payload), timeout=25)
    try:
        return r.json()
    except Exception:
        return {"status_code": r.status_code, "text": r.text}
