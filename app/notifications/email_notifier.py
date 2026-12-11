"""SMTP Email notification channel using environment configuration."""

from email.message import EmailMessage
import smtplib


def send_email_alert(
    config: dict,
    recipient: str,
    title: str,
    message: str,
    test_mode: bool = True,
) -> tuple[str, str]:
    """Send an alert email via SMTP or simulate safely when test_mode is enabled."""
    if not recipient:
        return "Failed", "Recipient email address is not configured."

    if test_mode:
        print(f"[EMAIL TEST MODE] To: {recipient} | Subject: {title} | Body: {message}", flush=True)
        return "Simulated (Test Mode)", ""

    server_host = config.get("MAIL_SERVER", "")
    port = int(config.get("MAIL_PORT", 587))
    use_tls = bool(config.get("MAIL_USE_TLS", True))
    username = config.get("MAIL_USERNAME", "")
    password = config.get("MAIL_PASSWORD", "")
    sender = config.get("MAIL_FROM", "") or username

    if not server_host or not username or not password:
        return "Failed", "SMTP credentials (MAIL_SERVER, MAIL_USERNAME, MAIL_PASSWORD) are missing in .env."

    try:
        msg = EmailMessage()
        msg["Subject"] = f"[MediStock Intelligence] {title}"
        msg["From"] = sender
        msg["To"] = recipient
        msg.set_content(message)

        with smtplib.SMTP(server_host, port, timeout=10) as smtp:
            if use_tls:
                smtp.starttls()
            smtp.login(username, password)
            smtp.send_message(msg)
        return "Sent", ""
    except Exception as exc:
        return "Failed", f"SMTP error: {exc}"
