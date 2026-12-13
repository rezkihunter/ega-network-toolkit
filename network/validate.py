import ipaddress
from urllib.parse import urlparse

HOST_CHARS = set(
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789.-_:[]"
)
LABEL_CHARS = set(
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789-"
)

MAX_PORT = 65535
MAX_HOST_LENGTH = 253
MAX_LABEL_LENGTH = 63
VALID_SCHEMES = ("http", "https")


def is_valid_host(host):
    """True for a bare IPv6 literal, IPv4 address, or DNS hostname.

    Bracketed IPv6 (``[::1]``), ``host:port`` strings, malformed IPv4
    addresses (``999.1.1.1``, ``192.168.1``), empty labels, and labels
    starting/ending with a hyphen are rejected even though downstream
    socket calls would only fail later (or worse, silently misbehave).
    A single trailing dot (FQDN form, ``example.com.``) is allowed.
    """
    if not isinstance(host, str) or not host or host.startswith("-"):
        return False
    if len(host) > MAX_HOST_LENGTH:
        return False

    if ":" in host:
        try:
            ipaddress.IPv6Address(host)
        except ValueError:
            return False
        return True

    if any(char not in HOST_CHARS for char in host):
        return False
    if "[" in host or "]" in host:
        return False

    name = host[:-1] if host.endswith(".") else host
    if not name:
        return False

    labels = name.split(".")
    for label in labels:
        if not 1 <= len(label) <= MAX_LABEL_LENGTH:
            return False
        if label.startswith("-") or label.endswith("-"):
            return False
        if any(char not in LABEL_CHARS for char in label):
            return False

    # All-numeric dotted forms must be real IPv4 addresses; inet_aton
    # would otherwise reinterpret "192.168.1" or "999.1.1.1" quietly.
    if len(labels) > 1 and all(label.isdigit() for label in labels):
        try:
            ipaddress.IPv4Address(name)
        except ValueError:
            return False

    return True


def parse_port(value):
    if isinstance(value, bool):
        raise ValueError(f"invalid port: {value!r}")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f"invalid port: {value!r}")
        value = int(value)
    try:
        port = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"invalid port: {value!r}") from None
    if not 1 <= port <= MAX_PORT:
        raise ValueError(f"port out of range: {value!r}")
    return port


def is_valid_url(url):
    if not isinstance(url, str) or not url:
        return False
    if url != url.strip() or any(char.isspace() for char in url):
        return False
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname
        # Accessing .port raises ValueError for non-numeric or
        # out-of-range ports ("example.com:abc", ":99999") that
        # urlparse otherwise accepts silently.
        _ = parsed.port
    except ValueError:
        return False
    if parsed.scheme not in VALID_SCHEMES:
        return False
    return is_valid_host(hostname or "")
