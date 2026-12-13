# ega-network-toolkit

Personal networking & automation toolkit

Pure Python standard library, no dependencies. Requires Python 3.9+.

## Install

```bash
# From GitHub (pinned to a release tag):
pip install git+https://github.com/rezkihunter/ega-network-toolkit@v1.1.0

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

Exit code `0` = success/online/open (or `--help`/`--version`), `1` = failure/offline/closed or invalid input.

Standalone ping module (both forms work):

```bash
python3 network/ping.py 8.8.8.8 [count]
python3 -m network.ping 8.8.8.8 [count]
```

Safety limits: scan is capped at 5000 ports and 2s per port, and ranges
are validated (ports 1-65535, start <= end) before anything is scanned;
`http` only allows `http`/`https` URLs with a valid host and port;
hosts given as IPv6 literals must be bare (`::1`, not `[::1]`).

## Tests

```bash
python3 -m unittest discover -s tests -t .
```
