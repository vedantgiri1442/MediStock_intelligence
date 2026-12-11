"""SMS Gateway API notification channel."""

import requests


def send_sms_alert(
    config: dict,
    recipient_phone: str,
    title: str,
    message: str,
    test_mode: bool = True,
) -> tuple[str, str]:
    """Send an SMS alert via configured SMS provider REST API or simulate in test mode."""
    if not recipient_phone:
        return "Failed", "Recipient SMS mobile number is not configured."

    if test_mode:
        print(f"[SMS TEST MODE] To: {recipient_phone} | {title}: {message}", flush=True)
        return "Simulated (Test Mode)", ""

    provider_url = config.get("SMS_PROVIDER_URL", "")
    api_key = config.get("SMS_API_KEY", "")
    sender_id = config.get("SMS_SENDER_ID", "MEDSTK")

    if not provider_url or not api_key:
        return "Failed", "SMS gateway credentials (SMS_PROVIDER_URL, SMS_API_KEY) are missing in .env."

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "to": recipient_phone,
        "sender_id": sender_id,
        "message": f"MediStock: {title} - {message}"[:320],
    }

    try:
        resp = requests.post(provider_url, json=payload, headers=headers, timeout=10)
        if 200 <= resp.status_code < 300:
            return "Sent", ""
        return "Failed", f"SMS Gateway HTTP {resp.status_code}: {resp.text[:250]}"
    except Exception as exc:
        return "Failed", f"SMS Gateway request error: {exc}"
