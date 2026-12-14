import ipaddress


def parse_subnet(spec, netmask=None):
    """Parse ``ip/prefix``, ``ip/netmask``, a bare IP, or ``ip`` + ``netmask``.

    Host bits may be set (``192.168.1.10/24`` is read as the network it
    belongs to). Returns a dict with network/broadcast/prefix and host
    counts; broadcast is None for IPv6. Raises ValueError on bad input.
    """
    if netmask is not None:
        spec = f"{spec}/{netmask}"
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError(f"invalid subnet: {spec!r}")
    spec = spec.strip()

    try:
        network = ipaddress.ip_network(spec, strict=False)
    except ValueError:
        raise ValueError(f"invalid subnet: {spec!r}") from None

    address_text = spec.split("/", 1)[0]
    try:
        address = ipaddress.ip_address(address_text)
    except ValueError:
        raise ValueError(f"invalid subnet: {spec!r}") from None

    total = network.num_addresses
    if network.version == 4:
        broadcast = network.broadcast_address
        if network.prefixlen == 32:
            usable, first, last = 1, network.network_address, broadcast
        elif network.prefixlen == 31:
            usable, first, last = 2, network.network_address, broadcast
        else:
            usable = total - 2
            first = network.network_address + 1
            last = broadcast - 1
    else:
        broadcast = None
        if total > 2:
            usable = total - 2
            first = network.network_address + 1
            last = network.broadcast_address - 1
        else:
            usable = total
            first = network.network_address
            last = network.broadcast_address

    return {
        "address": str(address),
        "network": str(network.network_address),
        "netmask": str(network.netmask),
        "prefixlen": network.prefixlen,
        "version": network.version,
        "broadcast": str(broadcast) if broadcast is not None else None,
        "total_addresses": total,
        "usable_hosts": usable,
        "first_host": str(first),
        "last_host": str(last),
        "is_private": network.is_private,
    }
