import socket


def resolve(host):
    """Return a list of (family, address) tuples, deduplicated and ordered."""
    records = []
    for info in socket.getaddrinfo(host, None):
        family = "IPv6" if info[0] == socket.AF_INET6 else "IPv4"
        address = info[4][0]
        if (family, address) not in records:
            records.append((family, address))
    return records
