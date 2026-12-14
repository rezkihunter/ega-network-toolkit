import re
import socket

from network.validate import is_valid_host

IANA_SERVER = "whois.iana.org"
WHOIS_PORT = 43
TIMEOUT = 10
MAX_BYTES = 1_000_000


def _query(server, query, timeout=TIMEOUT):
    chunks = []
    received = 0
    with socket.create_connection((server, WHOIS_PORT), timeout=timeout) as sock:
        sock.sendall(f"{query}\r\n".encode("utf-8", errors="replace"))
        while received < MAX_BYTES:
            chunk = sock.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
            received += len(chunk)
    return b"".join(chunks).decode("utf-8", errors="replace").strip()


def _find_referral(text, keys):
    pattern = re.compile(
        r"^\s*(?:" + "|".join(keys) + r"):\s*(\S+)", re.IGNORECASE | re.MULTILINE
    )
    match = pattern.search(text)
    if not match:
        return None
    server = match.group(1).strip().rstrip(".")
    return server if is_valid_host(server) else None


def whois(query, timeout=TIMEOUT):
    """Return WHOIS text for a domain or IP address.

    Asks whois.iana.org first, then follows its ``refer:`` server and at
    most one registrar referral (``Registrar WHOIS Server:`` /
    ``Whois Server:``), which is the usual chain for domains and IPs.
    Raises ValueError for invalid input, OSError on network failures.
    """
    if not is_valid_host(query):
        raise ValueError(f"invalid host or IP: {query!r}")

    text = _query(IANA_SERVER, query, timeout=timeout)
    if not text:
        raise OSError(f"empty WHOIS response from {IANA_SERVER}")

    server = _find_referral(text, ("refer",))
    if server and server.lower() != IANA_SERVER:
        referred = _query(server, query, timeout=timeout)
        if referred:
            text = referred
            nxt = _find_referral(
                text, (r"Registrar WHOIS Server", r"Whois Server")
            )
            if nxt and nxt.lower() != server.lower():
                try:
                    final = _query(nxt, query, timeout=timeout)
                except OSError:
                    final = ""
                if final:
                    text = final
    return text
