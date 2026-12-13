import ipaddress
import socket
from urllib.request import Request, urlopen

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
        try:
            is_loopback = ipaddress.ip_address(address).is_loopback
        except ValueError:
            is_loopback = address.startswith("127.") or address == "::1"
        return (is_loopback, address)

    return sorted(addresses, key=sort_key)


def public_ip(timeout=TIMEOUT):
    """Return the public IP reported by api.ipify.org.

    Raises ValueError if the response is not a valid IP address
    (e.g. an HTML error page), OSError on network failures.
    """
    request = Request(PUBLIC_IP_URL, headers={"User-Agent": "ega-network-toolkit"})
    with urlopen(request, timeout=timeout) as response:
        text = response.read().decode("utf-8", errors="replace").strip()
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        raise ValueError(f"invalid public IP response: {text!r}") from None
