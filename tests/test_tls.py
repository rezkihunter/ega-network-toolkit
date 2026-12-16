import contextlib
import io
import unittest
from datetime import datetime, timezone
from unittest import mock

from network import dns as dns_module
from network import tls as tls_module
from network.dns import reverse_resolve
from network.tls import _cert_summary, check_certificate
from network.ui import run_menu
from ega import main
import ega


def quiet_main(*args):
    with contextlib.redirect_stdout(io.StringIO()) as buffer:
        code = main(list(args))
    return code, buffer.getvalue()


CERT = {
    "subject": ((("commonName", "example.com"),),),
    "issuer": ((("organizationName", "Test CA"),), (("commonName", "Test Root"),)),
    "subjectAltName": (("DNS", "example.com"), ("DNS", "www.example.com")),
    "notBefore": "Jan  1 00:00:00 2026 GMT",
    "notAfter": "Dec 31 23:59:59 2036 GMT",
}


class CertSummaryTest(unittest.TestCase):
    def test_summary_parses_dates_san_and_expiry(self):
        now = datetime(2036, 12, 1, tzinfo=timezone.utc)
        summary = _cert_summary(CERT, now=now)
        self.assertEqual(summary["subject"], "commonName=example.com")
        self.assertEqual(summary["issuer"], "organizationName=Test CA, commonName=Test Root")
        self.assertEqual(summary["san"], ["DNS:example.com", "DNS:www.example.com"])
        self.assertEqual(summary["days_remaining"], 30)
        self.assertFalse(summary["is_expired"])

    def test_summary_flags_expired(self):
        now = datetime(2037, 1, 2, tzinfo=timezone.utc)
        self.assertTrue(_cert_summary(CERT, now=now)["is_expired"])

    def test_summary_rejects_empty_cert(self):
        with self.assertRaises(ValueError):
            _cert_summary({})


class CheckCertificateTest(unittest.TestCase):
    def test_success(self):
        tls_sock = mock.MagicMock()
        tls_sock.getpeercert.return_value = CERT
        tls_sock.__enter__.return_value = tls_sock
        context = mock.MagicMock()
        context.wrap_socket.return_value = tls_sock
        sock = mock.MagicMock()
        sock.__enter__.return_value = sock
        with mock.patch.object(tls_module.socket, "create_connection", return_value=sock), \
            mock.patch.object(tls_module.ssl, "create_default_context", return_value=context):
            result = check_certificate("example.com")
        self.assertIsNone(result["error"])
        self.assertEqual(result["port"], 443)
        self.assertEqual(result["subject"], "commonName=example.com")
        context.wrap_socket.assert_called_once()
        self.assertEqual(context.wrap_socket.call_args.kwargs["server_hostname"], "example.com")

    def test_connection_error_is_reported_not_raised(self):
        with mock.patch.object(
            tls_module.socket, "create_connection", side_effect=OSError("unreachable")
        ):
            result = check_certificate("example.com", 443)
        self.assertIn("unreachable", result["error"])
        self.assertIsNone(result["days_remaining"])


class ReverseResolveTest(unittest.TestCase):
    def test_valid_ip(self):
        with mock.patch.object(
            dns_module.socket, "gethostbyaddr", return_value=("dns.google", [], ["8.8.8.8"])
        ) as lookup:
            self.assertEqual(reverse_resolve("8.8.8.8"), "dns.google")
        lookup.assert_called_once_with("8.8.8.8")

    def test_hostname_is_rejected(self):
        with self.assertRaises(ValueError):
            reverse_resolve("example.com")


class CliTest(unittest.TestCase):
    def test_rdns_success(self):
        with mock.patch.object(ega, "reverse_resolve", return_value="dns.google"):
            code, output = quiet_main("rdns", "8.8.8.8")
        self.assertEqual(code, 0)
        self.assertIn("8.8.8.8 -> dns.google", output)

    def test_rdns_rejects_hostname(self):
        code, output = quiet_main("rdns", "example.com")
        self.assertEqual(code, 1)
        self.assertIn("Invalid IP", output)

    def test_rdns_no_ptr(self):
        with mock.patch.object(ega, "reverse_resolve", side_effect=OSError("no PTR")):
            code, output = quiet_main("rdns", "8.8.8.8")
        self.assertEqual(code, 1)
        self.assertIn("RDNS ERROR", output)

    def test_ssl_success(self):
        result = {
            "error": None, "subject": "commonName=example.com", "issuer": "CN=Test CA",
            "san": ["DNS:example.com"], "not_before": CERT["notBefore"],
            "not_after": CERT["notAfter"], "days_remaining": 30,
            "is_expired": False, "elapsed": 0.01,
        }
        with mock.patch.object(ega, "check_certificate", return_value=result) as check:
            code, output = quiet_main("ssl", "example.com")
        self.assertEqual(code, 0)
        self.assertIn("Expires in: 30 days", output)
        check.assert_called_once_with("example.com", 443)

    def test_ssl_expired_returns_1(self):
        result = {
            "error": None, "subject": "CN=x", "issuer": "CN=y", "san": [],
            "not_before": "a", "not_after": "b", "days_remaining": -1,
            "is_expired": True, "elapsed": 0.01,
        }
        with mock.patch.object(ega, "check_certificate", return_value=result):
            code, output = quiet_main("ssl", "example.com", "8443")
        self.assertEqual(code, 1)
        self.assertIn("EXPIRED", output)

    def test_ssl_rejects_bad_port_and_usage(self):
        code, _ = quiet_main("ssl", "example.com", "70000")
        self.assertEqual(code, 1)
        code, _ = quiet_main("ssl")
        self.assertEqual(code, 1)


class UiFlowTest(unittest.TestCase):
    def run_ui(self, values):
        calls = []

        def make(name):
            def handler(args):
                calls.append((name, list(args)))
                return 0

            return handler

        handlers = {name: make(name) for name in ("ssl", "rdns")}
        lines = []
        items = iter(values)

        def fake_input(prompt=""):
            try:
                return next(items)
            except StopIteration:
                raise EOFError from None

        code = run_menu(handlers, input_fn=fake_input, print_fn=lines.append, use_color=False)
        return code, calls

    def test_ssl_flow_defaults_port_443(self):
        code, calls = self.run_ui(["ssl", "example.com", "", "", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("ssl", ["example.com", "443"])])

    def test_rdns_flow_reprompts_on_hostname(self):
        code, calls = self.run_ui(["rdns", "example.com", "8.8.8.8", "", "0"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("rdns", ["8.8.8.8"])])
