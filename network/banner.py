import socket
import time

TIMEOUT = 3.0
MAX_BYTES = 8192
HTTP_PORTS = {80, 8000, 8080, 8888, 3128}
SMTP_PORTS = {25, 587}


def _probe(host, port):
    if port in HTTP_PORTS:
        return f"HEAD / HTTP/1.0\r\nHost: {host}\r\n\r\n".encode(
            "utf-8", errors="replace"
        )
    if port in SMTP_PORTS:
        return b"EHLO ega.local\r\n"
    return b""


def grab_banner(host, port, timeout=TIMEOUT):
    """Connect to host:port and read the service banner.

    Returns a dict with banner text, elapsed seconds, and error (None on
    success). Speaks-first services (SSH, FTP, SMTP, ...) just need a
    connect; HTTP ports get a HEAD request, SMTP ports an EHLO.
    """
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            probe = _probe(host, port)
            if probe:
                sock.sendall(probe)
            chunks = []
            received = 0
            while received < MAX_BYTES:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                chunks.append(chunk)
                received += len(chunk)
    except (OSError, OverflowError, ValueError, TypeError) as error:
        return {
            "banner": "",
            "elapsed": time.perf_counter() - start,
            "error": str(error),
        }
    text = b"".join(chunks)[:MAX_BYTES].decode("utf-8", errors="replace").strip()
    return {"banner": text, "elapsed": time.perf_counter() - start, "error": None}
