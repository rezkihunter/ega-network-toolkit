# ega-toolkit
Personal networking & automation toolkit

Pure Python standard library, no dependencies.

## Usage

```bash
python ega.py <command> [args]
```

| Command | Example | Description |
| --- | --- | --- |
| `ping` | `python ega.py ping 8.8.8.8` | Ping a host (4 packets), print ONLINE/OFFLINE |
| `ip` | `python ega.py ip [--public]` | Local addresses; `--public` also queries api.ipify.org |
| `dns` | `python ega.py dns example.com` | Resolve IPv4/IPv6 addresses |
| `port` | `python ega.py port example.com 443` | Check a single TCP port and measure latency |
| `scan` | `python ega.py scan host 1-1024` | Scan ports (`1-1024` or `22,80,443`), default 1-1024 |
| `http` | `python ega.py http https://example.com` | HTTP status, final URL, response time, server |

Exit code `0` = success/online/open, `1` = failure/offline/closed or invalid input.

Standalone ping module: `python network/ping.py <host>`

Safety limits: scan is capped at 5000 ports and 2s per port; `http` only allows `http`/`https` URLs.

## Tests

```bash
python -m unittest discover -s tests -t .
```
