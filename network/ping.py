import os
import subprocess
import sys

from network.validate import is_valid_host

COUNT = 4
TIMEOUT = 30


def count_flag():
    return "-n" if os.name == "nt" else "-c"


def ping(host):
    if not is_valid_host(host):
        print(f"Invalid host: {host}")
        return False

    try:
        result = subprocess.run(
            ["ping", count_flag(), str(COUNT), host],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=TIMEOUT,
        )
    except FileNotFoundError:
        print("ERROR: 'ping' command not found")
        return False
    except subprocess.TimeoutExpired:
        print(f"STATUS: TIMEOUT ({TIMEOUT}s)")
        return False

    output = (result.stdout or "") + (result.stderr or "")
    if output.strip():
        print(output.rstrip())

    online = result.returncode == 0
    print("STATUS: ONLINE" if online else "STATUS: OFFLINE")
    return online


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python ping.py <host>")
        sys.exit(1)

    sys.exit(0 if ping(sys.argv[1]) else 1)
