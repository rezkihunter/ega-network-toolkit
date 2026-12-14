import os
import subprocess

from network.validate import is_valid_host

DEFAULT_MAX_HOPS = 30
MAX_HOPS = 64
WAIT_SECONDS = 2


def traceroute_command(host, max_hops=DEFAULT_MAX_HOPS):
    """System traceroute command for this platform (per-hop wait differs)."""
    if os.name == "nt":
        return ["tracert", "-h", str(max_hops), "-w", str(WAIT_SECONDS * 1000), host]
    return ["traceroute", "-m", str(max_hops), "-w", str(WAIT_SECONDS), "-q", "1", host]


def _validate_max_hops(max_hops):
    if isinstance(max_hops, bool) or not isinstance(max_hops, int):
        raise ValueError(f"max hops must be an integer: {max_hops!r}")
    if not 1 <= max_hops <= MAX_HOPS:
        raise ValueError(f"max hops out of range (1-{MAX_HOPS}): {max_hops!r}")
    return max_hops


def traceroute(host, max_hops=DEFAULT_MAX_HOPS):
    """Trace the route to host; print hops. True when the command succeeds."""
    if not is_valid_host(host):
        print(f"Invalid host: {host}")
        return False
    max_hops = _validate_max_hops(max_hops)

    command = traceroute_command(host, max_hops)
    timeout = max_hops * (WAIT_SECONDS + 1) + 10
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError:
        print(f"ERROR: '{command[0]}' command not found")
        return False
    except subprocess.TimeoutExpired as error:
        partial = error.stdout or error.stderr or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        if partial.strip():
            print(partial.rstrip())
        print(f"STATUS: TIMEOUT ({timeout}s)")
        return False

    output = (result.stdout or "") + (result.stderr or "")
    if output.strip():
        print(output.rstrip())
    reached = result.returncode == 0
    print("STATUS: REACHED" if reached else "STATUS: INCOMPLETE")
    return reached
