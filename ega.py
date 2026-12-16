import difflib
import os
import sys

from network import __version__
from network.address import local_addresses, public_ip
from network.dns import resolve, reverse_resolve
from network.http import check_url
from network.banner import grab_banner
from network.ping import MAX_COUNT as PING_MAX_COUNT
from network.ping import ping
from network.speedtest import (
    DEFAULT_DOWNLOAD_MB,
    DEFAULT_UPLOAD_MB,
    MAX_DOWNLOAD_MB,
    MAX_UPLOAD_MB,
    MB,
    speedtest,
)
from network.subnet import parse_subnet
from network.tcp import check_port, parse_ports, scan_ports
from network.traceroute import MAX_HOPS as TRACEROUTE_MAX_HOPS
from network.tls import DEFAULT_PORT as TLS_DEFAULT_PORT
from network.tls import check_certificate
from network.traceroute import traceroute
from network.validate import is_valid_host, is_valid_url, parse_port
from network.whois import whois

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
  traceroute <host> [n]   Trace route to a host (default max 30 hops, 1-64)
  whois <domain|ip>       WHOIS record via whois.iana.org referral chain
  subnet <cidr> [mask]    Subnet info, e.g. ega subnet 192.168.1.10/24
  banner <host> <port>    Read the banner of a TCP service
  speedtest [down upload] Download/upload speed in MB (defaults 10/5, 0=skip up)
  ssl <host> [port]       TLS certificate subject, issuer, SAN, expiry (default 443)
  rdns <ip>               Reverse DNS: IP address to PTR hostname

Examples:
  ega ping 8.8.8.8
  ega scan example.com 80,443
  ega traceroute example.com
  ega subnet 192.168.1.0/24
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


def cmd_rdns(args):
    if len(args) != 1:
        print("Usage: python ega.py rdns <ip>")
        return 1

    address = args[0]
    try:
        hostname = reverse_resolve(address)
    except ValueError:
        print(f"Invalid IP address: {address}")
        return 1
    except OSError as error:
        print(f"RDNS ERROR: {error}")
        return 1

    print(f"{address} -> {hostname}")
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


def cmd_ssl(args):
    if len(args) not in (1, 2):
        print("Usage: python ega.py ssl <host> [port]")
        return 1

    host = args[0]
    if not is_valid_host(host):
        print(f"Invalid host: {host}")
        return 1

    port = TLS_DEFAULT_PORT
    if len(args) == 2:
        try:
            port = parse_port(args[1])
        except ValueError:
            print(f"Invalid port: {args[1]}")
            return 1

    result = check_certificate(host, port)
    if result["error"]:
        print(f"SSL ERROR: {result['error']}")
        return 1

    print(f"Host: {host}:{port}")
    if result["subject"]:
        print(f"Subject: {result['subject']}")
    if result["issuer"]:
        print(f"Issuer: {result['issuer']}")
    print(f"SAN: {', '.join(result['san']) if result['san'] else '-'}")
    print(f"Valid: {result['not_before']} -> {result['not_after']}")
    if result["is_expired"]:
        print("Expires: EXPIRED")
        return 1
    print(f"Expires in: {result['days_remaining']} days")
    print(f"Time: {result['elapsed'] * 1000:.0f} ms")
    return 0


def cmd_traceroute(args):
    if len(args) not in (1, 2):
        print("Usage: python ega.py traceroute <host> [max_hops]")
        return 1

    max_hops = 30
    if len(args) == 2:
        try:
            max_hops = int(args[1])
        except ValueError:
            print(f"Invalid max hops: {args[1]}")
            return 1
        if not 1 <= max_hops <= TRACEROUTE_MAX_HOPS:
            print(f"Invalid max hops: {args[1]}")
            return 1

    return 0 if traceroute(args[0], max_hops) else 1


def cmd_whois(args):
    if len(args) != 1:
        print("Usage: python ega.py whois <domain|ip>")
        return 1

    query = args[0]
    if not is_valid_host(query):
        print(f"Invalid host: {query}")
        return 1

    try:
        text = whois(query)
    except (OSError, ValueError) as error:
        print(f"WHOIS ERROR: {error}")
        return 1
    if not text:
        print("WHOIS ERROR: empty response")
        return 1
    print(text)
    return 0


def cmd_subnet(args):
    if len(args) not in (1, 2):
        print("Usage: python ega.py subnet <cidr> [netmask], e.g. subnet 192.168.1.10/24")
        return 1

    try:
        info = parse_subnet(args[0], args[1] if len(args) == 2 else None)
    except ValueError:
        print(f"Invalid subnet: {' '.join(args)}")
        return 1

    print(f"{info['address']}/{info['prefixlen']}")
    print(f"  Network:       {info['network']}")
    print(f"  Netmask:       {info['netmask']}")
    if info["broadcast"] is not None:
        print(f"  Broadcast:     {info['broadcast']}")
    print(f"  Total:         {info['total_addresses']}")
    print(f"  Usable hosts:  {info['usable_hosts']}")
    print(f"  First host:    {info['first_host']}")
    print(f"  Last host:     {info['last_host']}")
    print(f"  Private:       {'yes' if info['is_private'] else 'no'}")
    return 0


def cmd_banner(args):
    if len(args) != 2:
        print("Usage: python ega.py banner <host> <port>")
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

    result = grab_banner(host, port)
    if result["error"]:
        print(f"BANNER ERROR: {result['error']}")
        return 1
    if not result["banner"]:
        print(f"{host}:{port} no banner")
        return 1
    print(f"{host}:{port}")
    print(result["banner"])
    return 0


def _parse_mb(value, low, high, label):
    try:
        number = int(value)
    except ValueError:
        print(f"Invalid {label} size: {value}")
        return None
    if not low <= number <= high:
        print(f"Invalid {label} size: {value}")
        return None
    return number


def _print_speed(label, result):
    if result["error"]:
        print(f"{label}: ERROR ({result['error']})")
    elif result["mbps"] is not None:
        size_mb = result["bytes"] / MB
        print(
            f"{label}: {result['mbps']:.2f} Mbps "
            f"({size_mb:.1f} MB in {result['elapsed']:.1f}s)"
        )


def cmd_speedtest(args):
    if len(args) > 2:
        print("Usage: python ega.py speedtest [download_mb] [upload_mb]")
        return 1

    download_mb = DEFAULT_DOWNLOAD_MB
    upload_mb = DEFAULT_UPLOAD_MB
    if len(args) >= 1:
        download_mb = _parse_mb(args[0], 1, MAX_DOWNLOAD_MB, "download")
        if download_mb is None:
            return 1
    if len(args) == 2:
        upload_mb = _parse_mb(args[1], 0, MAX_UPLOAD_MB, "upload")
        if upload_mb is None:
            return 1

    result = speedtest(download_mb * MB, upload_mb * MB)
    if result["ping_ms"] is not None:
        print(f"Ping: {result['ping_ms']:.0f} ms")
    _print_speed("Download", result["download"])
    if upload_mb:
        _print_speed("Upload", result["upload"])
    return 0 if result["download"]["mbps"] is not None else 1


COMMANDS = {
    "ping": cmd_ping,
    "ip": cmd_ip,
    "dns": cmd_dns,
    "port": cmd_port,
    "scan": cmd_scan,
    "http": cmd_http,
    "traceroute": cmd_traceroute,
    "whois": cmd_whois,
    "subnet": cmd_subnet,
    "banner": cmd_banner,
    "speedtest": cmd_speedtest,
    "ssl": cmd_ssl,
    "rdns": cmd_rdns,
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
