"""Interactive terminal UI for ega-network-toolkit.

A guided, numbered menu on top of the plain CLI commands: every tool asks
for its input with examples and defaults, re-asks on invalid input, and
remembers the last host/URL/port in the session so Enter can reuse it.
Pure standard library, like the rest of the toolkit.

The menu itself is presentation only -- it collects arguments and forwards
them to the same ``cmd_*`` handlers the CLI uses (injected by ``ega.py``),
so results, exit semantics, and validation stay identical.
"""

import ipaddress
import os
import sys

from network.ping import MAX_COUNT as PING_MAX_COUNT
from network.speedtest import MAX_DOWNLOAD_MB, MAX_UPLOAD_MB
from network.subnet import parse_subnet
from network.tcp import parse_ports
from network.traceroute import DEFAULT_MAX_HOPS, MAX_HOPS
from network.validate import is_valid_host, is_valid_url, parse_port

# (key, judul menu, deskripsi singkat, contoh untuk prompt)
TOOLS = (
    ("ping", "Ping", "Cek host online/offline", "8.8.8.8"),
    ("ip", "Info IP", "Alamat lokal perangkat ini", None),
    ("dns", "DNS", "Resolusi nama menjadi alamat IP", "example.com"),
    ("port", "Port", "Cek satu port TCP terbuka?", "443"),
    ("scan", "Scan", "Pindai banyak port sekaligus", "1-1024"),
    ("http", "HTTP", "Cek status & kecepatan URL", "https://example.com"),
    ("traceroute", "Traceroute", "Jalur ke host, hop demi hop", "8.8.8.8"),
    ("whois", "WHOIS", "Info domain/IP dari server WHOIS", "example.com"),
    ("subnet", "Subnet", "Hitung network/broadcast/host CIDR", "192.168.1.0/24"),
    ("banner", "Banner", "Baca banner TCP service di port", "22"),
    ("speedtest", "Speedtest", "Ukur kecepatan download/upload", "10"),
    ("ssl", "SSL/TLS", "Cek sertifikat & masa berlaku", "example.com"),
    ("rdns", "RDNS", "Reverse DNS: IP jadi hostname", "8.8.8.8"),
)

COMMON_PORTS = "21,22,23,25,53,80,110,143,443,445,993,995,3306,3389,5900,6379,8080,8443,27017"
DEFAULT_SCAN_SPEC = "1-1024"

CANCEL_WORDS = {"batal", "back", "cancel", "kembali", "q", "quit", "exit"}
EXIT_WORDS = {"0", "q", "quit", "exit", "keluar"}
HELP_WORDS = {"help", "bantuan", "?"}
MENU_RULE = "-" * 64
YES_WORDS = {"y", "ya", "yes", "true", "1"}
NO_WORDS = {"n", "tidak", "no", "false", "0"}


class _Cancelled(Exception):
    """User asked to abort the current prompt/flow (or EOF/Ctrl+C)."""


def colors_enabled(stream=None):
    """True when ANSI colour is safe: tty output, no NO_COLOR/dumb TERM."""
    if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return False
    isatty = getattr(stream if stream is not None else sys.stdout, "isatty", None)
    return bool(isatty and isatty())


class _Style:
    def __init__(self, enabled):
        self.enabled = enabled

    def wrap(self, text, code):
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def header(self, text):
        return self.wrap(text, "1;36")

    def dim(self, text):
        return self.wrap(text, "2")

    def warn(self, text):
        return self.wrap(text, "1;33")


class Prompter:
    """Guided questions with examples, defaults, and re-ask on bad input."""

    def __init__(self, input_fn=input, print_fn=print, style=None):
        self.input_fn = input_fn
        self.print_fn = print_fn
        self.style = style if style is not None else _Style(colors_enabled())

    def say(self, text=""):
        self.print_fn(text)

    def warn(self, text):
        self.print_fn(self.style.warn(text))

    def ask(self, prompt):
        """Read one stripped line; EOF/Ctrl+C become _Cancelled."""
        try:
            raw = self.input_fn(prompt)
        except (EOFError, KeyboardInterrupt):
            raise _Cancelled from None
        return raw.strip()

    def text(self, label, example=None, default=""):
        while True:
            if default:
                suffix = f" [{default}]"
            elif example:
                suffix = f" (contoh: {example})"
            else:
                suffix = ""
            value = self.ask(f"{label}{suffix}: ")
            if value.lower() in CANCEL_WORDS:
                raise _Cancelled
            if value:
                return value
            if default:
                return default
            self.warn("Tidak boleh kosong -- ketik nilai, atau 'batal' untuk kembali.")

    def host(self, default="", example="example.com / 8.8.8.8 / ::1", label="Host"):
        while True:
            value = self.text(label, example=example, default=default)
            if is_valid_host(value):
                return value
            self.warn(f"{label} tidak valid: {value!r}. Coba: example.com, 8.8.8.8, ::1")

    def ip(self, default="", example="8.8.8.8 / 2606:2800::1"):
        while True:
            value = self.text("IP", example=example, default=default)
            try:
                ipaddress.ip_address(value)
            except ValueError:
                self.warn(f"IP tidak valid: {value!r}. Coba: 8.8.8.8, ::1")
                continue
            return value

    def url(self, default="", example="https://example.com"):
        while True:
            value = self.text("URL", example=example, default=default)
            if "://" not in value:
                value = "https://" + value
                self.say(self.style.dim(f"(skema ditambahkan: {value})"))
            if is_valid_url(value):
                return value
            self.warn(f"URL tidak valid: {value!r}. Contoh: https://example.com")

    def port(self, default="", example="443 (umum: 22, 80, 443, 8080)"):
        while True:
            value = self.text("Port", example=example, default=default)
            try:
                return parse_port(value)
            except ValueError:
                self.warn(f"Port harus angka 1-65535, bukan {value!r}.")

    def number(self, label, default, low, high):
        while True:
            value = self.text(label, example=str(default), default=str(default))
            try:
                number = int(value)
            except ValueError:
                number = None
            if number is not None and low <= number <= high:
                return number
            self.warn(f"{label} harus bilangan {low}-{high}.")

    def count(self, default=4):
        return self.number("Jumlah ping", default, 1, PING_MAX_COUNT)

    def subnet(self, default=""):
        while True:
            value = self.text(
                "Subnet CIDR", example="192.168.1.0/24", default=default
            )
            try:
                parse_subnet(value)
            except ValueError:
                self.warn(f"Subnet tidak valid: {value!r}. Contoh: 192.168.1.0/24")
                continue
            return value

    def yes_no(self, label, default=False):
        suffix = "[Y/n]" if default else "[y/N]"
        while True:
            value = self.ask(f"{label} {suffix}: ").lower()
            if value in CANCEL_WORDS:
                raise _Cancelled
            if not value:
                return default
            if value in YES_WORDS:
                return True
            if value in NO_WORDS:
                return False
            self.warn("Jawab y (ya) atau n (tidak).")

    def scan_spec(self):
        self.say("Port yang dipindai:")
        self.say(f" 1  {'Default':<10} {DEFAULT_SCAN_SPEC}")
        self.say(f" 2  {'Port umum':<10} {COMMON_PORTS}")
        self.say(f" 3  {'Custom':<10} mis. 1-100 atau 22,80,443")
        while True:
            choice = self.ask("Pilihan [1]: ").lower()
            if choice in CANCEL_WORDS:
                raise _Cancelled
            if choice in ("", "1"):
                return DEFAULT_SCAN_SPEC
            if choice == "2":
                return COMMON_PORTS
            if choice == "3":
                return self._custom_scan_spec()
            self.warn("Pilih 1, 2, atau 3 (Enter = 1).")

    def _custom_scan_spec(self):
        while True:
            value = self.text("Rentang/list port", example="1-100 atau 22,80,443")
            try:
                parse_ports(value)  # validate before scanning anything
                return value
            except ValueError as error:
                self.warn(f"Port tidak valid: {error}")

    def pause(self):
        """Wait before returning to the menu; False means leave the menu."""
        try:
            self.input_fn("\nTekan Enter untuk kembali ke menu...")
        except (EOFError, KeyboardInterrupt):
            return False
        return True


def _resolve_choice(choice, handlers):
    """Map menu input to a tool key, 'exit', 'help', or None when unknown."""
    key = choice.strip().lower()
    if key in EXIT_WORDS:
        return "exit"
    if key in HELP_WORDS:
        return "help"
    names = [tool[0] for tool in TOOLS if tool[0] in handlers]
    if key.isdigit() and 1 <= int(key) <= len(names):
        return names[int(key) - 1]
    return key if key in names else None


def _show_menu(prompter, version):
    prompter.say()
    title = "EGA Network Toolkit"
    prompter.say(prompter.style.header(f"{title} {version}".rstrip()))
    prompter.say(prompter.style.dim(MENU_RULE))
    prompter.say("Pilih tool (nomor atau nama):")
    prompter.say()
    for index, (key, label, desc, example) in enumerate(TOOLS, start=1):
        hint = f"  contoh: {example}" if example else ""
        number = prompter.style.header(f"{index:>2}")
        prompter.say(f" {number}  {label:<12}{desc}{hint}")
    prompter.say()
    exit_number = prompter.style.header(f"{0:>2}")
    prompter.say(f" {exit_number}  {'Keluar':<12}".rstrip())
    prompter.say(prompter.style.dim(MENU_RULE))
    prompter.say(
        prompter.style.dim(
            "Enter = pakai nilai dalam [kurung] | 'batal' = kembali | 'help' = cara pakai"
        )
    )


def _show_help(prompter, tool_count):
    prompter.say()
    prompter.say(prompter.style.header("Cara pakai"))
    prompter.say(f"- Ketik nomor 1-{tool_count} atau nama tool (mis. ping, dns, subnet).")
    prompter.say("- Tekan Enter pada prompt = pakai nilai default dalam [kurung].")
    prompter.say("- Ketik 'batal' kapan saja untuk kembali ke menu.")
    prompter.say("- Ketik 0 atau 'keluar' untuk keluar.")
    prompter.say(
        prompter.style.dim("Contoh: pilih ping, lalu Enter pada prompt jumlah = 4x ping.")
    )


def _run_flow(prompter, name, handlers, state):
    """Ask for inputs for one tool, then call its normal CLI handler.

    Returns the handler's exit code so the menu can report failures.
    """
    if name == "ping":
        host = prompter.host(default=state["host"])
        state["host"] = host
        return handlers["ping"]([host, str(prompter.count())])
    elif name == "ip":
        args = ["--public"] if prompter.yes_no("Tampilkan juga IP publik? (butuh internet)") else []
        return handlers["ip"](args)
    elif name == "dns":
        host = prompter.host(default=state["host"])
        state["host"] = host
        return handlers["dns"]([host])
    elif name == "port":
        host = prompter.host(default=state["host"])
        state["host"] = host
        port = prompter.port(default=state["port"])
        state["port"] = str(port)
        return handlers["port"]([host, str(port)])
    elif name == "scan":
        host = prompter.host(default=state["host"])
        state["host"] = host
        return handlers["scan"]([host, prompter.scan_spec()])
    elif name == "http":
        url = prompter.url(default=state["url"])
        state["url"] = url
        return handlers["http"]([url])
    elif name == "traceroute":
        host = prompter.host(default=state["host"])
        state["host"] = host
        hops = prompter.number("Maks hop", DEFAULT_MAX_HOPS, 1, MAX_HOPS)
        return handlers["traceroute"]([host, str(hops)])
    elif name == "whois":
        host = prompter.host(
            default=state["host"], label="Domain/IP", example="example.com / 8.8.8.8"
        )
        state["host"] = host
        return handlers["whois"]([host])
    elif name == "subnet":
        return handlers["subnet"]([prompter.subnet()])
    elif name == "banner":
        host = prompter.host(default=state["host"])
        state["host"] = host
        port = prompter.port(default=state["port"])
        state["port"] = str(port)
        return handlers["banner"]([host, str(port)])
    elif name == "speedtest":
        prompter.say("Ukur kecepatan ke speed.cloudflare.com.")
        prompter.say(
            prompter.style.dim(
                "Enter = default 10 MB download / 5 MB upload. Upload 0 = hanya download."
            )
        )
        download_mb = prompter.number("Download (MB)", 10, 1, MAX_DOWNLOAD_MB)
        upload_mb = prompter.number("Upload (MB, 0=lewati)", 5, 0, MAX_UPLOAD_MB)
        return handlers["speedtest"]([str(download_mb), str(upload_mb)])
    elif name == "ssl":
        host = prompter.host(default=state["host"])
        state["host"] = host
        port = prompter.port(default=state["port"] or "443")
        state["port"] = str(port)
        return handlers["ssl"]([host, str(port)])
    elif name == "rdns":
        return handlers["rdns"]([prompter.ip()])
    else:  # pragma: no cover - _resolve_choice only returns known keys
        raise KeyError(name)


def run_menu(handlers, version="", input_fn=input, print_fn=print, use_color=None):
    """Show the menu until the user exits; return a process exit code."""
    style = _Style(colors_enabled() if use_color is None else use_color)
    prompter = Prompter(input_fn=input_fn, print_fn=print_fn, style=style)
    state = {"host": "", "url": "", "port": ""}

    while True:
        _show_menu(prompter, version)
        try:
            choice = prompter.ask("Pilih: ")
        except _Cancelled:  # EOF / Ctrl+C at the menu prompt
            prompter.say("Sampai jumpa!")
            return 0

        if not choice.strip():
            continue

        name = _resolve_choice(choice, handlers)
        if name == "exit":
            prompter.say("Sampai jumpa!")
            return 0
        if name == "help":
            tool_count = sum(1 for tool in TOOLS if tool[0] in handlers)
            _show_help(prompter, tool_count)
            continue
        if name is None:
            if choice.strip().lower() in CANCEL_WORDS:
                prompter.say(
                    prompter.style.dim(
                        "Tidak ada yang dibatalkan -- pilih nomor/nama tool, "
                        "atau 0 untuk keluar."
                    )
                )
                continue
            prompter.warn(
                f"Pilihan tidak dikenal: {choice!r}. "
                "Ketik nomor tool, nama tool, atau 'help' untuk cara pakai."
            )
            continue

        try:
            result = _run_flow(prompter, name, handlers, state)
        except _Cancelled:
            prompter.say(prompter.style.dim("Dibatalkan, kembali ke menu."))
            continue
        except KeyboardInterrupt:  # e.g. Ctrl+C during a long ping
            prompter.say(prompter.style.dim("Dibatalkan, kembali ke menu."))
            continue
        except Exception as error:  # a tool must never kill the whole menu
            prompter.warn(f"Terjadi kesalahan: {error}")
        else:
            prompter.say(prompter.style.dim(MENU_RULE))
            if result:
                prompter.warn(f"Perintah selesai dengan status gagal ({result}).")

        if not prompter.pause():
            prompter.say("Sampai jumpa!")
            return 0
