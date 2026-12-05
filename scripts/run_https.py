"""Run the app over https on your local network so phone browsers allow the GPS button.

Phone browsers only give location to secure (https) pages. This script makes a
self-signed certificate for this computer's Wi-Fi address and starts the app on it.

Usage:   python scripts/run_https.py [--port 8443]
Needs:   pip install cryptography        (one time)

On the phone: open the printed https address, tap "Advanced" and then
"Proceed / Continue" past the certificate warning (it is your own computer),
then press "Use my GPS".
"""
from __future__ import annotations

import argparse
import datetime
import ipaddress
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CERT_DIR = ROOT / "certs"


def lan_ip() -> str:
    """The address other devices on the Wi-Fi use to reach this computer."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))      # no packet is sent; this just picks the outgoing interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def make_cert(ip: str) -> tuple[Path, Path]:
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError:
        sys.exit("The 'cryptography' package is needed once to make the certificate.\n"
                 "Run:  pip install cryptography   and then run this script again.")

    CERT_DIR.mkdir(exist_ok=True)
    cert_path, key_path = CERT_DIR / f"rtrwh-{ip}.pem", CERT_DIR / f"rtrwh-{ip}-key.pem"
    if cert_path.exists() and key_path.exists():
        return cert_path, key_path

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "RTRWH local")])
    now = datetime.datetime.now(datetime.timezone.utc)
    san = x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                                       x509.IPAddress(ipaddress.ip_address(ip))])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=365)).add_extension(san, critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                           serialization.NoEncryption()))
    return cert_path, key_path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8443)
    ap.add_argument("--ip", default=None, help="override the detected Wi-Fi address")
    a = ap.parse_args()
    ip = a.ip or lan_ip()
    cert, key = make_cert(ip)
    print(f"\n  On this computer:  https://localhost:{a.port}\n  On your phone:     https://{ip}:{a.port}   (same Wi-Fi)\n"
          "  Tap Advanced > Proceed past the certificate warning. Press Ctrl+C to stop.\n")
    import uvicorn
    sys.path.insert(0, str(ROOT))
    uvicorn.run("backend.app:app", host="0.0.0.0", port=a.port, ssl_certfile=str(cert), ssl_keyfile=str(key))


if __name__ == "__main__":
    main()
