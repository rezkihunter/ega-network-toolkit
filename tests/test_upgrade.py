"""Regression tests for bugs found in the v1.1.0 audit."""

import contextlib
import http.client
import io
import socket
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from network import address as address_module
from network import dns as dns_module
from network import http as http_module
from network import ping as ping_module
from network import tcp as tcp_module
from network.address import public_ip
from network.dns import resolve
from network.http import check_url
from network.ping import ping, wait_flag
from network.tcp import check_port, parse_ports, scan_ports
from network.validate import is_valid_host, is_valid_url, parse_port
from ega import main

REPO_ROOT = Path(__file__).resolve().parent.parent


def quiet(func, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()) as buffer:
        result = func(*args, **kwargs)
    return result, buffer.getvalue()


def addr_info(family, address):
    return (family, socket.SOCK_STREAM, 6, "", (address, 0))


class HostValidationUpgradeTest(unittest.TestCase):
    def test_rejects_hosts_that_were_previously_accepted(self):
        for host in (
            "[::1]",
            "999.999.1.1",
            "192.168.1",
            "a..b",
            "...",
            ":",
            ":::1",
            "example.com:443",
            "bad-.com",
            "a" * 64 + ".com",
        ):
            self.assertFalse(is_valid_host(host), host)

    def test_accepts_legitimate_hosts(self):
        for host in ("example.com", "example.com.", "192.168.1.1", "::1", "localhost"):
            self.assertTrue(is_valid_host(host), host)

    def test_rejects_non_strings(self):
        self.assertFalse(is_valid_host(None))
        self.assertFalse(is_valid_host(123))

    def test_parse_port_rejects_truncation_and_bool(self):
        with self.assertRaises(ValueError):
            parse_port(443.9)
        with self.assertRaises(ValueError):
            parse_port(True)
        self.assertEqual(parse_port(443.0), 443)

    def test_url_with_invalid_port_is_rejected(self):
        self.assertFalse(is_valid_url("http://example.com:99999"))
        self.assertFalse(is_valid_url("http://example.com:abc"))
        self.assertFalse(is_valid_url("http://[::1"))
        self.assertTrue(is_valid_url("http://[::1]:8080/path"))


class TcpUpgradeTest(unittest.TestCase):
    def test_reversed_range_is_rejected_not_swapped(self):
        with self.assertRaises(ValueError):
            parse_ports("90-80")

    def test_oversized_range_rejected(self):
        with self.assertRaises(ValueError):
            parse_ports("1-100000")

    def test_malformed_ranges_rejected(self):
        for spec in ("80-", "80-82-84", "abc-def"):
            with self.assertRaises(ValueError, msg=spec):
                parse_ports(spec)

    def test_scan_deduplicates_ports(self):
        with mock.patch.object(
            tcp_module, "check_port", return_value=(True, 0.0)
        ):
            self.assertEqual(scan_ports("example.com", [443, 443, 22]), [22, 443])

    def test_scan_rejects_zero_workers(self):
        with self.assertRaises(ValueError):
            scan_ports("example.com", [443], workers=0)

    def test_check_port_survives_overflow_error(self):
        with mock.patch.object(
            tcp_module.socket, "create_connection", side_effect=OverflowError("bad port")
        ):
            is_open, _ = check_port("example.com", 99999)
        self.assertFalse(is_open)


class HttpUpgradeTest(unittest.TestCase):
    def test_invalid_port_url_reports_error_instead_of_raising(self):
        result = check_url("http://example.com:abc")
        self.assertIsNone(result["status"])
        self.assertIn("nonnumeric port", result["error"])

    def test_http_error_without_url_falls_back_to_request_url(self):
        # Python 3.9 HTTPError.geturl() raises KeyError('file') when fp is None.
        import email.message
        from urllib.error import HTTPError

        error = HTTPError(
            "https://example.com", 404, "Not Found", email.message.Message(), None
        )
        error.geturl = mock.Mock(side_effect=KeyError("file"))
        with mock.patch.object(http_module, "urlopen", side_effect=error):
            result = check_url("https://example.com")
        self.assertEqual(result["status"], 404)
        self.assertEqual(result["final_url"], "https://example.com")
        self.assertIsNone(result["error"])

    def test_malformed_response_reports_error_instead_of_raising(self):
        with mock.patch.object(
            http_module, "urlopen", side_effect=http.client.BadStatusLine("junk")
        ):
            result = check_url("https://example.com")
        self.assertIsNone(result["status"])
        self.assertIsNotNone(result["error"])


class AddressUpgradeTest(unittest.TestCase):
    def test_public_ip_rejects_non_ip_response(self):
        response = mock.MagicMock()
        response.read.return_value = b"<html>503</html>"
        response.__enter__.return_value = response
        with mock.patch.object(address_module, "urlopen", return_value=response):
            with self.assertRaises(ValueError):
                public_ip()


class DnsUpgradeTest(unittest.TestCase):
    def test_non_ip_families_are_skipped(self):
        # AF_UNIX does not exist on Windows; any non-INET family works.
        non_ip_family = getattr(socket, "AF_UNIX", 9999)
        infos = [
            addr_info(non_ip_family, "/tmp/socket"),
            addr_info(socket.AF_INET, "93.184.216.34"),
        ]
        with mock.patch.object(dns_module.socket, "getaddrinfo", return_value=infos):
            self.assertEqual(resolve("example.com"), [("IPv4", "93.184.216.34")])


class PingUpgradeTest(unittest.TestCase):
    def test_wait_flag_uses_platform_specific_unit(self):
        flag = wait_flag()
        self.assertIn(flag[0], ("-W", "-w"))
        self.assertTrue(flag[1].isdigit())

    def test_ping_count_is_passed_to_command(self):
        result = mock.Mock(returncode=0, stdout="reply", stderr="")
        with mock.patch.object(ping_module.subprocess, "run", return_value=result) as run:
            online = quiet(ping, "example.com", 2)[0]
        self.assertTrue(online)
        self.assertEqual(run.call_args[0][0][2], "2")

    def test_ping_rejects_invalid_count_without_subprocess(self):
        with mock.patch.object(ping_module.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                ping("example.com", 0)
        run.assert_not_called()

    def test_standalone_ping_script_imports(self):
        # Regression: `python network/ping.py <host>` used to crash with
        # ModuleNotFoundError. An invalid host exits before any ping
        # binary or network access is needed.
        completed = subprocess.run(
            [sys.executable, str(REPO_ROOT / "network" / "ping.py"), "-n"],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=REPO_ROOT,
        )
        self.assertEqual(completed.returncode, 1)
        self.assertIn("Invalid host", completed.stdout)
        self.assertNotIn("ModuleNotFoundError", completed.stderr)


class CliUpgradeTest(unittest.TestCase):
    def test_help_exits_zero(self):
        for argv in (["--help"], ["-h"], ["help"]):
            code, output = quiet(main, argv)
            self.assertEqual(code, 0, argv)
            self.assertIn("Usage:", output)

    def test_version_exits_zero(self):
        code, output = quiet(main, ["--version"])
        self.assertEqual(code, 0)
        self.assertIn("ega-network-toolkit 1.1.0", output)

    def test_ping_count_must_be_a_number(self):
        code, output = quiet(main, ["ping", "127.0.0.1", "abc"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid count", output)

    def test_ping_count_out_of_range(self):
        code, output = quiet(main, ["ping", "127.0.0.1", "99999"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid count", output)


if __name__ == "__main__":
    unittest.main()
