"""Entry point for running MediStock Intelligence locally (supports optional --https for mobile live camera)."""

import argparse
import datetime
import ipaddress
import os
import socket
from pathlib import Path

from app import create_app

app = create_app()


def get_lan_ip() -> str:
    """Best-effort local Wi-Fi IPv4 address for mobile phone access."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def ensure_self_signed_cert(cert_dir: Path) -> tuple[str, str]:
    """Generate a local self-signed SSL cert/key for HTTPS mobile camera testing."""
    cert_dir.mkdir(parents=True, exist_ok=True)
    cert_path = cert_dir / "dev_cert.pem"
    key_path = cert_dir / "dev_key.pem"
    if cert_path.exists() and key_path.exists():
        return str(cert_path), str(key_path)

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MediStock Local")])
    lan_ip = get_lan_ip()
    san_list = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    try:
        san_list.append(x509.IPAddress(ipaddress.ip_address(lan_ip)))
    except ValueError:
        pass

    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(san_list), critical=False)
        .sign(key, hashes.SHA256())
    )

    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return str(cert_path), str(key_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run MediStock Intelligence server")
    parser.add_argument("--https", action="store_true", help="Enable HTTPS for live mobile camera over LAN")
    args, _ = parser.parse_known_args()

    host = os.getenv("FLASK_RUN_HOST", "0.0.0.0")
    port = int(os.getenv("FLASK_RUN_PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "True").lower() in {"1", "true", "yes"}
    use_https = args.https or os.getenv("USE_HTTPS", "false").lower() in {"1", "true", "yes"}

    ssl_ctx = None
    if use_https:
        ssl_ctx = ensure_self_signed_cert(Path(__file__).resolve().parent / "instance")

    app.run(host=host, port=port, debug=debug, ssl_context=ssl_ctx, threaded=True)
