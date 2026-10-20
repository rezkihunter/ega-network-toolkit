import socket
from urllib.request import urlopen

PUBLIC_IP_URL = "https://api.ipify.org"
TIMEOUT = 10


def local_addresses():
    """Return unique local addresses, loopback entries last."""
    addresses = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            addresses.add(info[4][0])
    except OSError:
        pass

    if not addresses:
        addresses.add("127.0.0.1")

    def sort_key(address):
        return (address.startswith("127.") or address == "::1", address)

    return sorted(addresses, key=sort_key)


def public_ip(timeout=TIMEOUT):
    """Return the public IP reported by api.ipify.org."""
    with urlopen(PUBLIC_IP_URL, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace").strip()
