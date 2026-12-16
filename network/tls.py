import socket
import ssl
import time
from datetime import datetime, timezone

TIMEOUT = 15
DEFAULT_PORT = 443


def _format_name(name):
    parts = []
    for rdn in name or ():
        for key, value in rdn:
            parts.append(f"{key}={value}")
    return ", ".join(parts)


def _parse_cert_time(value):
    normalized = " ".join(value.split())
    parsed = datetime.strptime(normalized, "%b %d %H:%M:%S %Y %Z")
    return parsed.replace(tzinfo=timezone.utc)


def _cert_summary(cert, now=None):
    if not cert:
        raise ValueError("empty certificate")
    now = now if now is not None else datetime.now(timezone.utc)
    not_after = _parse_cert_time(cert["notAfter"])
    return {
        "subject": _format_name(cert.get("subject")),
        "issuer": _format_name(cert.get("issuer")),
        "san": [f"{kind}:{value}" for kind, value in cert.get("subjectAltName", ())],
        "not_before": cert["notBefore"],
        "not_after": cert["notAfter"],
        "days_remaining": int((not_after - now).total_seconds() // 86400),
        "is_expired": not_after < now,
    }


def check_certificate(host, port=DEFAULT_PORT, timeout=TIMEOUT):
    """Return certificate info for host:port, or an ``error`` field on failure.

    The handshake is verified against the system trust store, so an
    untrusted/self-signed/expired-at-handshake cert is reported as an
    error rather than silently accepted. A cert that verifies but has
    since expired is still summarised, with ``is_expired`` set.
    """
    start = time.perf_counter()
    try:
        context = ssl.create_default_context()
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=host) as tls_sock:
                cert = tls_sock.getpeercert()
        result = _cert_summary(cert)
        result.update(
            {
                "host": host,
                "port": port,
                "error": None,
                "elapsed": time.perf_counter() - start,
            }
        )
        return result
    except (OSError, ValueError) as error:
        return {
            "host": host,
            "port": port,
            "subject": "",
            "issuer": "",
            "san": [],
            "not_before": None,
            "not_after": None,
            "days_remaining": None,
            "is_expired": False,
            "error": str(error),
            "elapsed": time.perf_counter() - start,
        }
