import ipaddress
import socket


def resolve(host):
    """Return a list of (family, address) tuples, deduplicated and ordered."""
    records = []
    seen = set()
    for info in socket.getaddrinfo(host, None):
        if info[0] == socket.AF_INET6:
            family = "IPv6"
        elif info[0] == socket.AF_INET:
            family = "IPv4"
        else:
            # Ignore non-IP families (e.g. AF_UNIX) instead of
            # mislabelling them as IPv4.
            continue
        if not info[4]:
            continue
        address = info[4][0]
        record = (family, address)
        if record not in seen:
            seen.add(record)
            records.append(record)
    return records


def reverse_resolve(address):
    """Return the PTR hostname for an IPv4/IPv6 literal.

    Raises ValueError for non-IP input so a hostname is never quietly
    treated as an address, and OSError when no PTR record answers.
    """
    ipaddress.ip_address(address)
    hostname, _aliases, _addresses = socket.gethostbyaddr(address)
    return hostname
