import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

TIMEOUT = 2.0
MAX_WORKERS = 100
DEFAULT_RANGE = (1, 1024)
MAX_SCAN_PORTS = 5000


def check_port(host, port, timeout=TIMEOUT):
    """Return (is_open, elapsed_seconds) for a single TCP port."""
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, time.perf_counter() - start
    except OSError:
        return False, time.perf_counter() - start


def scan_ports(host, ports, timeout=TIMEOUT, workers=MAX_WORKERS):
    """Return a sorted list of open ports."""
    open_ports = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(check_port, host, port, timeout): port
            for port in ports
        }
        for future in as_completed(futures):
            port = futures[future]
            try:
                is_open, _ = future.result()
            except OSError:
                is_open = False
            if is_open:
                open_ports.append(port)
    return sorted(open_ports)


def parse_ports(spec, default=DEFAULT_RANGE):
    if spec is None:
        return list(range(default[0], default[1] + 1))

    ports = set()
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            low, _, high = part.partition("-")
            low, high = int(low), int(high)
            if low > high:
                low, high = high, low
            ports.update(range(low, high + 1))
        else:
            ports.add(int(part))

    if not ports:
        raise ValueError("no ports given")
    if len(ports) > MAX_SCAN_PORTS:
        raise ValueError(f"too many ports (max {MAX_SCAN_PORTS})")
    for port in ports:
        if not 1 <= port <= 65535:
            raise ValueError(f"port out of range: {port}")
    return sorted(ports)
