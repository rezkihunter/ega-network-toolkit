import os
import sys

from network import __version__
from network.address import local_addresses, public_ip
from network.dns import resolve
from network.http import check_url
from network.ping import MAX_COUNT as PING_MAX_COUNT
from network.ping import ping
from network.tcp import check_port, parse_ports, scan_ports
from network.validate import is_valid_host, is_valid_url, parse_port

VERSION = __version__

USAGE = """Usage:
  python ega.py ping <host> [count]
  python ega.py ip [--public]
  python ega.py dns <host>
  python ega.py port <host> <port>
  python ega.py scan <host> [1-1024 | 22,80,443]
  python ega.py http <url>
  python ega.py (--help | --version)"""


def cmd_ping(args):
    if len(args) not in (1, 2):
        print("Usage: python ega.py ping <host> [count]")
        return 1

    count = 4
    if len(args) == 2:
        try:
            count = int(args[1])
        except ValueError:
            print(f"Invalid count: {args[1]}")
            return 1
        if not 1 <= count <= PING_MAX_COUNT:
            print(f"Invalid count: {args[1]}")
            return 1

    return 0 if ping(args[0], count) else 1


def cmd_ip(args):
    show_public = False
    for arg in args:
        if arg == "--public":
            show_public = True
        else:
            print(f"Unknown option: {arg}")
            return 1

    print("Local addresses:")
    for address in local_addresses():
        print(f"  {address}")

    if show_public:
        try:
            print(f"Public address: {public_ip()}")
        except (OSError, ValueError) as error:
            print(f"Public address: ERROR ({error})")
            return 1
    return 0


def cmd_dns(args):
    if len(args) != 1:
        print("Usage: python ega.py dns <host>")
        return 1

    host = args[0]
    if not is_valid_host(host):
        print(f"Invalid host: {host}")
        return 1

    try:
        records = resolve(host)
    except OSError as error:
        print(f"DNS ERROR: {error}")
        return 1

    if not records:
        print(f"{host} -> no addresses")
        return 1

    for family, address in records:
        print(f"{host} [{family}] -> {address}")
    return 0


def cmd_port(args):
    if len(args) != 2:
        print("Usage: python ega.py port <host> <port>")
        return 1

    host, raw_port = args
    if not is_valid_host(host):
        print(f"Invalid host: {host}")
        return 1

    try:
        port = parse_port(raw_port)
    except ValueError:
        print(f"Invalid port: {raw_port}")
        return 1

    is_open, elapsed = check_port(host, port)
    state = "OPEN" if is_open else "CLOSED"
    print(f"{host}:{port} {state} ({elapsed * 1000:.0f} ms)")
    return 0 if is_open else 1


def cmd_scan(args):
    if len(args) not in (1, 2):
        print("Usage: python ega.py scan <host> [1-1024 | 22,80,443]")
        return 1

    host = args[0]
    if not is_valid_host(host):
        print(f"Invalid host: {host}")
        return 1

    try:
        ports = parse_ports(args[1] if len(args) == 2 else None)
    except ValueError as error:
        print(f"Invalid port range: {error}")
        return 1

    open_ports = scan_ports(host, ports)
    if not open_ports:
        print(f"{host}: no open ports in {len(ports)} scanned")
        return 1

    print(f"{host}: {len(open_ports)} open of {len(ports)} scanned")
    for port in open_ports:
        print(f"  {port}")
    return 0


def cmd_http(args):
    if len(args) != 1:
        print("Usage: python ega.py http <url>")
        return 1

    url = args[0]
    if not is_valid_url(url):
        print(f"Invalid URL: {url}")
        return 1

    result = check_url(url)
    if result["error"]:
        print(f"HTTP ERROR: {result['error']}")
        return 1

    print(f"URL: {result['final_url']}")
    print(f"Status: {result['status']}")
    print(f"Time: {result['elapsed'] * 1000:.0f} ms")
    if result["server"]:
        print(f"Server: {result['server']}")
    if result["content_type"]:
        print(f"Content-Type: {result['content_type']}")
    return 0 if 200 <= result["status"] < 400 else 1


COMMANDS = {
    "ping": cmd_ping,
    "ip": cmd_ip,
    "dns": cmd_dns,
    "port": cmd_port,
    "scan": cmd_scan,
    "http": cmd_http,
}


HELP_COMMANDS = ("-h", "--help", "help")
VERSION_COMMANDS = ("-V", "--version", "version")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv

    if not args:
        print(USAGE)
        return 1

    command, rest = args[0], args[1:]
    if command in HELP_COMMANDS:
        print(USAGE)
        return 0
    if command in VERSION_COMMANDS:
        print(f"ega-network-toolkit {VERSION}")
        return 0

    handler = COMMANDS.get(command)
    if handler is None:
        print(f"Unknown command: {command}")
        print(USAGE)
        return 1

    return handler(rest)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        sys.exit(1)
