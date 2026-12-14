"""Interactive terminal UI for ega-network-toolkit.

A guided, numbered menu on top of the plain CLI commands: every tool asks
for its input with examples and defaults, re-asks on invalid input, and
remembers the last host/URL/port in the session so Enter can reuse it.
Pure standard library, like the rest of the toolkit.

The menu itself is presentation only -- it collects arguments and forwards
them to the same ``cmd_*`` handlers the CLI uses (injected by ``ega.py``),
so results, exit semantics, and validation stay identical.
"""

import os
import sys

from network.ping import MAX_COUNT as PING_MAX_COUNT
from network.tcp import parse_ports
from network.validate import is_valid_host, is_valid_url, parse_port

# (key, judul menu, deskripsi singkat, contoh untuk prompt)
TOOLS = (
    ("ping", "Ping", "Cek host online/offline", "8.8.8.8"),
    ("ip", "Info IP", "Alamat lokal perangkat ini", None),
    ("dns", "DNS", "Resolusi nama menjadi alamat IP", "example.com"),
    ("port", "Port", "Cek satu port TCP terbuka?", "443"),
    ("scan", "Scan", "Pindai banyak port sekaligus", "1-1024"),
    ("http", "HTTP", "Cek status & kecepatan URL", "https://example.com"),
)

COMMON_PORTS = "21,22,23,25,53,80,110,143,443,445,993,995,3306,3389,5900,6379,8080,8443,27017"
DEFAULT_SCAN_SPEC = "1-1024"

CANCEL_WORDS = {"batal", "back", "cancel", "kembali", "q", "quit", "exit"}
EXIT_WORDS = {"0", "q", "quit", "exit", "keluar"}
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

    def host(self, default="", example="example.com / 8.8.8.8 / ::1"):
        while True:
            value = self.text("Host", example=example, default=default)
            if is_valid_host(value):
                return value
            self.warn(f"Host tidak valid: {value!r}. Coba: example.com, 8.8.8.8, ::1")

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

    def count(self, default=4):
        while True:
            value = self.text("Jumlah ping", example=str(default), default=str(default))
            try:
                number = int(value)
            except ValueError:
                number = None
            if number is not None and 1 <= number <= PING_MAX_COUNT:
                return number
            self.warn(f"Jumlah ping harus bilangan 1-{PING_MAX_COUNT}.")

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
        self.say(f" 1  Default  {DEFAULT_SCAN_SPEC}")
        self.say(f" 2  Port umum  {COMMON_PORTS}")
        self.say(" 3  Custom     mis. 1-100 atau 22,80,443")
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
    """Map menu input to a tool key, 'exit', or None when unknown."""
    key = choice.strip().lower()
    if key in EXIT_WORDS:
        return "exit"
    names = [tool[0] for tool in TOOLS if tool[0] in handlers]
    if key.isdigit() and 1 <= int(key) <= len(names):
        return names[int(key) - 1]
    return key if key in names else None


def _show_menu(prompter, version):
    prompter.say()
    title = "EGA Network Toolkit"
    prompter.say(prompter.style.header(f"{title} {version}".rstrip()))
    prompter.say("Pilih tool (nomor atau nama):")
    prompter.say()
    for index, (key, label, desc, example) in enumerate(TOOLS, start=1):
        hint = f"  contoh: {example}" if example else ""
        prompter.say(f" {index}  {label:<8} {desc}{hint}")
    prompter.say()
    prompter.say(" 0  Keluar")
    prompter.say(prompter.style.dim("Ketik 'batal' kapan saja untuk kembali ke menu."))


def _run_flow(prompter, name, handlers, state):
    """Ask for inputs for one tool, then call its normal CLI handler."""
    if name == "ping":
        host = prompter.host(default=state["host"])
        state["host"] = host
        handlers["ping"]([host, str(prompter.count())])
    elif name == "ip":
        args = ["--public"] if prompter.yes_no("Tampilkan juga IP publik? (butuh internet)") else []
        handlers["ip"](args)
    elif name == "dns":
        host = prompter.host(default=state["host"])
        state["host"] = host
        handlers["dns"]([host])
    elif name == "port":
        host = prompter.host(default=state["host"])
        state["host"] = host
        port = prompter.port(default=state["port"])
        state["port"] = str(port)
        handlers["port"]([host, str(port)])
    elif name == "scan":
        host = prompter.host(default=state["host"])
        state["host"] = host
        handlers["scan"]([host, prompter.scan_spec()])
    elif name == "http":
        url = prompter.url(default=state["url"])
        state["url"] = url
        handlers["http"]([url])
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

        name = _resolve_choice(choice, handlers)
        if name == "exit":
            prompter.say("Sampai jumpa!")
            return 0
        if name is None:
            prompter.warn(
                f"Pilihan tidak dikenal: {choice!r}. "
                "Ketik nomor 1-6, nama tool, atau 0 untuk keluar."
            )
            continue

        try:
            _run_flow(prompter, name, handlers, state)
        except _Cancelled:
            prompter.say(prompter.style.dim("Dibatalkan, kembali ke menu."))
            continue
        except KeyboardInterrupt:  # e.g. Ctrl+C during a long ping
            prompter.say(prompter.style.dim("Dibatalkan, kembali ke menu."))
            continue
        except Exception as error:  # a tool must never kill the whole menu
            prompter.warn(f"Terjadi kesalahan: {error}")

        if not prompter.pause():
            prompter.say("Sampai jumpa!")
            return 0
