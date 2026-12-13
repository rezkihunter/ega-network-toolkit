import os
import subprocess
import sys

try:
    from network.validate import is_valid_host
except ImportError:  # executed as `python network/ping.py ...`
    from validate import is_valid_host

COUNT = 4
WAIT_SECONDS = 2
TIMEOUT = 30
MAX_COUNT = 1000


def count_flag():
    return "-n" if os.name == "nt" else "-c"


def wait_flag():
    """Per-packet wait flag: the unit differs per platform.

    Windows ``-w`` and macOS ``-W`` take milliseconds, GNU/Linux
    ``-W`` takes seconds.
    """
    if os.name == "nt":
        return ["-w", str(WAIT_SECONDS * 1000)]
    if sys.platform == "darwin":
        return ["-W", str(WAIT_SECONDS * 1000)]
    return ["-W", str(WAIT_SECONDS)]


def _validate_count(count):
    if isinstance(count, bool) or not isinstance(count, int):
        raise ValueError(f"count must be an integer: {count!r}")
    if not 1 <= count <= MAX_COUNT:
        raise ValueError(f"count out of range (1-{MAX_COUNT}): {count!r}")
    return count


def ping(host, count=COUNT):
    if not is_valid_host(host):
        print(f"Invalid host: {host}")
        return False
    count = _validate_count(count)

    timeout = max(TIMEOUT, count * (WAIT_SECONDS + 1) + 10)
    command = ["ping", count_flag(), str(count), *wait_flag(), host]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError:
        print("ERROR: 'ping' command not found")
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

    online = result.returncode == 0
    print("STATUS: ONLINE" if online else "STATUS: OFFLINE")
    return online


USAGE = "Usage: python network/ping.py <host> [count]"


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 1 and args[0] in ("-h", "--help", "help"):
        print(USAGE)
        sys.exit(0)
    if not 1 <= len(args) <= 2:
        print(USAGE)
        sys.exit(1)

    ping_count = COUNT
    if len(args) == 2:
        try:
            ping_count = _validate_count(int(args[1]))
        except ValueError:
            print(f"Invalid count: {args[1]}")
            sys.exit(1)

    sys.exit(0 if ping(args[0], ping_count) else 1)
