# ega-network-toolkit

Personal networking & automation toolkit

Pure Python standard library, no dependencies. Requires Python 3.9+.

## Install

```bash
# From GitHub (pinned to a release tag):
pip install git+https://github.com/rezkihunter/ega-network-toolkit@v1.3.0

# Or clone and run without installing:
git clone https://github.com/rezkihunter/ega-network-toolkit.git
```

After installing, the `ega-network-toolkit` (alias `ega`) command is
available on your PATH:

```bash
ega-network-toolkit --help
ega-network-toolkit ping 8.8.8.8
```

## Usage

```bash
python3 ega.py <command> [args]
python3 ega.py --help     # show usage
python3 ega.py --version  # show version
```

| Command | Example | Description |
| --- | --- | --- |
| `ping` | `python3 ega.py ping 8.8.8.8 4` | Ping a host (default 4 packets, optional count 1-1000), print ONLINE/OFFLINE |
| `ip` | `python3 ega.py ip [--public]` | Local addresses; `--public` also queries api.ipify.org and validates the reply is an IP |
| `dns` | `python3 ega.py dns example.com` | Resolve IPv4/IPv6 addresses |
| `port` | `python3 ega.py port example.com 443` | Check a single TCP port and measure latency |
| `scan` | `python3 ega.py scan host 1-1024` | Scan ports (`1-1024` or `22,80,443`), default 1-1024 |
| `http` | `python3 ega.py http https://example.com` | HTTP status, final URL, response time, server |
| `traceroute` | `python3 ega.py traceroute example.com 30` | Route hops to a host via the system `traceroute`/`tracert` (default 30 hops, max 64) |
| `whois` | `python3 ega.py whois example.com` | WHOIS record for a domain/IP, following the whois.iana.org referral chain |
| `subnet` | `python3 ega.py subnet 192.168.1.10/24` | Network, netmask, broadcast, and usable-host range for a CIDR (or `ip netmask`) |
| `banner` | `python3 ega.py banner example.com 22` | TCP service banner (HEAD probe on HTTP ports, EHLO on SMTP) |
| `speedtest` | `python3 ega.py speedtest 10 5` | Ping + download/upload Mbps via speed.cloudflare.com (MB sizes, upload `0` skips) |
| `ssl` | `python3 ega.py ssl example.com [443]` | TLS certificate subject, issuer, SAN, validity, and days until expiry (verified handshake; exit 1 if expired) |
| `rdns` | `python3 ega.py rdns 8.8.8.8` | Reverse DNS: PTR hostname for an IPv4/IPv6 literal |

Exit code `0` = success/online/open (or `--help`/`--version`), `1` = failure/offline/closed or invalid input.

## Interactive menu

No arguments needed — in a terminal, `ega` (or `ega ui` anywhere) opens a
guided numbered menu, so you do not have to memorise flags:

```bash
ega        # in a terminal: opens the interactive menu
ega ui     # same menu, explicit (alias: ega menu)
python3 ega.py ui
```

```text
EGA Network Toolkit 1.3.0
Pilih tool (nomor atau nama):

 1  Ping     Cek host online/offline  contoh: 8.8.8.8
 2  Info IP  Alamat lokal perangkat ini
 3  DNS      Resolusi nama menjadi alamat IP  contoh: example.com
 ...
 12 SSL/TLS  Cek sertifikat & masa berlaku  contoh: example.com
 13 RDNS     Reverse DNS: IP jadi hostname  contoh: 8.8.8.8
 0  Keluar
```

- Pick by number (`1`–`13`) or by name (`ping`, `dns`, ...); `0`/`keluar` exits.
  Type `help` at the menu for a short usage guide; an empty Enter just
  redraws the menu, and a failed tool is flagged before the pause prompt.
- Each tool asks for its input with an example and a default (ping count,
  common ports for scan, `https://` is added to bare URLs), and re-asks with
  a friendly hint when the answer is invalid. Type `batal` at any prompt to
  return to the menu; Ctrl+C/Ctrl+D also exit cleanly.
- The last host, URL, and port are remembered for the session — press Enter
  to reuse them.
- Colour is automatic on terminals and off when piped (`NO_COLOR=1` disables
  it). With no arguments but no terminal attached (scripts/pipes), `ega`
  still prints usage and exits `1`, exactly as before.
- A mistyped command suggests the closest match (e.g. `pingg` -> `ping`).

Standalone ping module (both forms work):

```bash
python3 network/ping.py 8.8.8.8 [count]
python3 -m network.ping 8.8.8.8 [count]
```

Safety limits: scan is capped at 5000 ports and 2s per port, and ranges
are validated (ports 1-65535, start <= end) before anything is scanned;
`http` only allows `http`/`https` URLs with a valid host and port;
hosts given as IPv6 literals must be bare (`::1`, not `[::1]`).
`traceroute` is capped at 64 hops, `whois` reads at most 1 MB per server,
`banner` at most 8 KB, and `speedtest` at 100 MB download / 25 MB upload.

## Tests

```bash
python3 -m unittest discover -s tests -t .
```
