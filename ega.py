import difflib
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
  ega <command> [args]          (alias: ega-network-toolkit)
  ega ui                        interactive menu with guided prompts
  python ega.py <command> [args]

Commands:
  ping <host> [count]     Ping a host (default count 4, range 1-1000)
  ip [--public]           Show local addresses (--public: add public IP)
  dns <host>              Resolve a host to IPv4/IPv6 addresses
  port <host> <port>      Check one TCP port, e.g. ega port example.com 443
  scan <host> [spec]      Scan ports; spec is 1-1024 (default) or 22,80,443
  http <url>              Check URL status, e.g. ega http https://example.com

Examples:
  ega ping 8.8.8.8
  ega scan example.com 80,443
  ega ui                  interactive menu with guided prompts

Options:
  -h, --help              Show this help
  -V, --version           Show version

Run `ega` with no arguments in a terminal to open the interactive menu."""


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
UI_COMMANDS = ("ui", "menu", "interactive")


def _is_interactive_terminal():
    """True only when stdin+stdout are real terminals.

    Scripts, pipes, and tests capture output, so they keep the classic
    usage-and-exit-1 behaviour instead of hanging on menu prompts.
    """
    stdin_tty = getattr(sys.stdin, "isatty", None)
    stdout_tty = getattr(sys.stdout, "isatty", None)
    return bool(stdin_tty and stdin_tty() and stdout_tty and stdout_tty())


def _run_ui():
    # Imported lazily: the plain CLI needs no menu code, and network.ui
    # receives the handlers instead of importing this module (no cycle).
    from network.ui import run_menu

    return run_menu(COMMANDS, version=VERSION)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv

    if not args:
        if _is_interactive_terminal():
            return _run_ui()
        print(USAGE)
        return 1

    command, rest = args[0], args[1:]
    if command in HELP_COMMANDS:
        print(USAGE)
        return 0
    if command in VERSION_COMMANDS:
        print(f"ega-network-toolkit {VERSION}")
        return 0
    if command in UI_COMMANDS:
        return _run_ui()

    handler = COMMANDS.get(command)
    if handler is None:
        print(f"Unknown command: {command}")
        suggestion = difflib.get_close_matches(
            command, list(COMMANDS) + list(UI_COMMANDS), n=1
        )
        if suggestion:
            print(f"Did you mean '{suggestion[0]}'?")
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
