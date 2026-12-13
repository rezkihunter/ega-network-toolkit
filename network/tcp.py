import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

TIMEOUT = 2.0
MAX_WORKERS = 100
DEFAULT_RANGE = (1, 1024)
MAX_SCAN_PORTS = 5000
MAX_PORT = 65535


def check_port(host, port, timeout=TIMEOUT):
    """Return (is_open, elapsed_seconds) for a single TCP port."""
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, time.perf_counter() - start
    except (OSError, OverflowError, ValueError, TypeError):
        return False, time.perf_counter() - start


def scan_ports(host, ports, timeout=TIMEOUT, workers=MAX_WORKERS):
    """Return a sorted list of open ports (duplicates removed)."""
    if workers < 1:
        raise ValueError("workers must be at least 1")

    unique_ports = sorted(set(ports))
    if not unique_ports:
        return []

    open_ports = []
    with ThreadPoolExecutor(max_workers=min(workers, len(unique_ports))) as executor:
        futures = {
            executor.submit(check_port, host, port, timeout): port
            for port in unique_ports
        }
        for future in as_completed(futures):
            port = futures[future]
            try:
                is_open, _ = future.result()
            except (OSError, OverflowError, ValueError, TypeError):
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
            low_text, _, high_text = part.partition("-")
            try:
                low, high = int(low_text), int(high_text)
            except ValueError:
                raise ValueError(f"invalid port range: {part!r}") from None
            if low > high:
                raise ValueError(
                    f"invalid port range (start > end): {part!r}"
                )
            # Validate range and size BEFORE materialising it, so a spec
            # like "1-999999999" is rejected instead of allocating a
            # giant set first.
            if not 1 <= low <= MAX_PORT or not 1 <= high <= MAX_PORT:
                raise ValueError(f"port out of range in range: {part!r}")
            if high - low + 1 > MAX_SCAN_PORTS:
                raise ValueError(f"too many ports (max {MAX_SCAN_PORTS})")
            ports.update(range(low, high + 1))
        else:
            try:
                port = int(part)
            except ValueError:
                raise ValueError(f"invalid port: {part!r}") from None
            if not 1 <= port <= MAX_PORT:
                raise ValueError(f"port out of range: {port}")
            ports.add(port)

    if not ports:
        raise ValueError("no ports given")
    if len(ports) > MAX_SCAN_PORTS:
        raise ValueError(f"too many ports (max {MAX_SCAN_PORTS})")
    return sorted(ports)
