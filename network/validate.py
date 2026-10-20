from urllib.parse import urlparse

HOST_CHARS = set(
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789.-_:[]"
)

MAX_PORT = 65535
VALID_SCHEMES = ("http", "https")


def is_valid_host(host):
    if not host or host.startswith("-"):
        return False
    return all(char in HOST_CHARS for char in host)


def parse_port(value):
    try:
        port = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"invalid port: {value!r}")
    if not 1 <= port <= MAX_PORT:
        raise ValueError(f"port out of range: {value!r}")
    return port


def is_valid_url(url):
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in VALID_SCHEMES:
        return False
    return is_valid_host(parsed.hostname or "")
