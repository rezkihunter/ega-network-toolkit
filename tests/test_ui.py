import unittest
from unittest import mock

from network.ui import Prompter, _Cancelled, run_menu
from ega import main


def make_input(values):
    items = iter(values)

    def fake_input(prompt=""):
        try:
            return next(items)
        except StopIteration:
            raise EOFError from None

    return fake_input


def recorder():
    """Fake CLI handlers that record (name, args) instead of doing I/O."""
    calls = []

    def make(name):
        def handler(args):
            calls.append((name, list(args)))
            return 0

        return handler

    handlers = {
        name: make(name)
        for name in (
            "ping", "ip", "dns", "port", "scan", "http",
            "traceroute", "whois", "subnet", "banner", "speedtest",
        )
    }
    return handlers, calls


def run(values):
    handlers, calls = recorder()
    lines = []
    code = run_menu(
        handlers,
        version="1.1.0",
        input_fn=make_input(values),
        print_fn=lines.append,
        use_color=False,
    )
    return code, "\n".join(lines), calls


def prompter(values):
    lines = []
    return Prompter(input_fn=make_input(values), print_fn=lines.append), lines


class MenuTest(unittest.TestCase):
    def test_ip_by_number_without_public(self):
        code, output, calls = run(["2", "n", "", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("ip", [])])
        self.assertIn("Info IP", output)

    def test_ip_by_name_with_public(self):
        code, _, calls = run(["ip", "ya", "", "keluar"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("ip", ["--public"])])

    def test_ping_uses_default_count_on_empty(self):
        code, _, calls = run(["ping", "8.8.8.8", "", "", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("ping", ["8.8.8.8", "4"])])

    def test_last_host_is_offered_as_default(self):
        code, _, calls = run(
            ["ping", "8.8.8.8", "", "", "1", "", "2", "", "0"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(calls[1], ("ping", ["8.8.8.8", "2"]))

    def test_unknown_choice_reprompts_instead_of_exiting(self):
        code, output, calls = run(["99", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertIn("tidak dikenal", output)

    def test_eof_at_menu_exits_cleanly(self):
        code, output, calls = run([])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertIn("Sampai jumpa", output)

    def test_batal_aborts_flow_and_returns_to_menu(self):
        code, output, calls = run(["dns", "batal", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertIn("Dibatalkan", output)

    def test_http_url_without_scheme_gets_https(self):
        code, _, calls = run(["http", "example.com", "", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("http", ["https://example.com"])])

    def test_scan_common_ports(self):
        code, _, calls = run(["scan", "example.com", "2", "", "0"])
        self.assertEqual(code, 0)
        name, args = calls[0]
        self.assertEqual(name, "scan")
        self.assertIn("443", args[1])
        self.assertIn("8080", args[1])

    def test_subnet_by_name_reprompts_until_valid(self):
        code, _, calls = run(["subnet", "nope", "192.168.1.0/24", "", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("subnet", ["192.168.1.0/24"])])

    def test_banner_flow(self):
        code, _, calls = run(["banner", "example.com", "22", "", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("banner", ["example.com", "22"])])

    def test_speedtest_uses_default_sizes_on_empty(self):
        code, output, calls = run(["speedtest", "", "", "", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("speedtest", ["10", "5"])])
        self.assertIn("speed.cloudflare.com", output)
        self.assertIn("Upload 0 = hanya download", output)

    def test_menu_numbers_align_for_two_digits(self):
        code, output, _ = run([])
        self.assertEqual(code, 0)
        self.assertIn(" 9  Subnet", output)
        self.assertIn("10  Banner", output)
        self.assertIn("11  Speedtest", output)
        self.assertIn("cara pakai", output)

    def test_empty_choice_at_menu_redraws_without_warning(self):
        code, output, calls = run(["", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertNotIn("tidak dikenal", output)

    def test_batal_at_menu_explains_instead_of_warning(self):
        code, output, calls = run(["batal", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertIn("Tidak ada yang dibatalkan", output)
        self.assertNotIn("tidak dikenal", output)

    def test_help_at_menu_shows_usage_without_running_a_tool(self):
        code, output, calls = run(["help", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertIn("Cara pakai", output)
        self.assertIn("1-11", output)

    def test_failed_handler_status_is_reported(self):
        lines = []
        handlers = {"ping": lambda args: 1}
        code = run_menu(
            handlers,
            version="1.3.0",
            input_fn=make_input(["ping", "8.8.8.8", "", "", "0"]),
            print_fn=lines.append,
            use_color=False,
        )
        self.assertEqual(code, 0)
        self.assertIn("status gagal (1)", "\n".join(lines))


class PrompterTest(unittest.TestCase):
    def test_host_reprompts_until_valid(self):
        p, lines = prompter(["bad host!", "example.com"])
        self.assertEqual(p.host(), "example.com")
        self.assertIn("tidak valid", "\n".join(lines))

    def test_count_reprompts_on_garbage_and_out_of_range(self):
        p, _ = prompter(["abc", "0", "3"])
        self.assertEqual(p.count(), 3)

    def test_count_empty_returns_default(self):
        p, _ = prompter([""])
        self.assertEqual(p.count(), 4)

    def test_yes_no_parsing(self):
        p, _ = prompter(["ya"])
        self.assertTrue(p.yes_no("Lanjut?"))
        p, _ = prompter([""])
        self.assertFalse(p.yes_no("Lanjut?"))
        p, _ = prompter(["mungkin", "n"])
        self.assertFalse(p.yes_no("Lanjut?"))

    def test_url_adds_https(self):
        p, _ = prompter(["example.com"])
        self.assertEqual(p.url(), "https://example.com")

    def test_port_reprompts_until_valid(self):
        p, _ = prompter(["abc", "70000", "443"])
        self.assertEqual(p.port(), 443)

    def test_scan_custom_validates_then_accepts(self):
        p, lines = prompter(["3", "abc", "80-82"])
        self.assertEqual(p.scan_spec(), "80-82")
        self.assertIn("tidak valid", "\n".join(lines))

    def test_number_reprompts_on_garbage_and_out_of_range(self):
        p, _ = prompter(["0", "999", "20"])
        self.assertEqual(p.number("Maks hop", 30, 1, 64), 20)

    def test_cancel_word_raises(self):
        p, _ = prompter(["batal"])
        with self.assertRaises(_Cancelled):
            p.host()


class MainUiDispatchTest(unittest.TestCase):
    def test_ui_command_opens_menu(self):
        with mock.patch("network.ui.run_menu", return_value=0) as menu:
            self.assertEqual(main(["ui"]), 0)
        menu.assert_called_once()
        self.assertEqual(menu.call_args.kwargs.get("version"), "1.3.0")

    def test_no_args_stays_usage_when_not_a_terminal(self):
        import contextlib
        import io

        with contextlib.redirect_stdout(io.StringIO()) as buffer:
            code = main([])
        self.assertEqual(code, 1)
        self.assertIn("Usage:", buffer.getvalue())

    def test_unknown_command_suggests_close_match(self):
        import contextlib
        import io

        with contextlib.redirect_stdout(io.StringIO()) as buffer:
            code = main(["pingg"])
        self.assertEqual(code, 1)
        self.assertIn("Unknown command: pingg", buffer.getvalue())
        self.assertIn("Did you mean 'ping'?", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
