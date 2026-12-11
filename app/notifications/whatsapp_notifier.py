"""WhatsApp Business Cloud API notification channel."""

import requests


def send_whatsapp_alert(
    config: dict,
    recipient_phone: str,
    title: str,
    message: str,
    test_mode: bool = True,
) -> tuple[str, str]:
    """Send a WhatsApp message via Meta WhatsApp Business Cloud API or simulate in test mode."""
    if not recipient_phone:
        return "Failed", "Recipient WhatsApp number is not configured."

    if test_mode:
        print(
            f"[WHATSAPP TEST MODE] To: {recipient_phone} | {title}: {message}",
            flush=True,
        )
        return "Simulated (Test Mode)", ""

    api_url = config.get("WHATSAPP_API_URL", "https://graph.facebook.com/v19.0").rstrip("/")
    phone_number_id = config.get("WHATSAPP_PHONE_NUMBER_ID", "")
    access_token = config.get("WHATSAPP_ACCESS_TOKEN", "")

    if not phone_number_id or not access_token:
        return (
            "Failed",
            "WhatsApp Cloud API credentials (WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_ACCESS_TOKEN) are missing in .env.",
        )

    endpoint = f"{api_url}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient_phone.replace("+", "").replace(" ", ""),
        "type": "text",
        "text": {"body": f"*{title}*\n{message}"},
    }

    try:
        resp = requests.post(endpoint, json=payload, headers=headers, timeout=10)
        if 200 <= resp.status_code < 300:
            return "Sent", ""
        return "Failed", f"WhatsApp API HTTP {resp.status_code}: {resp.text[:250]}"
    except Exception as exc:
        return "Failed", f"WhatsApp API request error: {exc}"
