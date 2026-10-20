import contextlib
import email.message
import io
import socket
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError

from network import address as address_module
from network import dns as dns_module
from network import http as http_module
from network import tcp as tcp_module
from network.address import local_addresses, public_ip
from network.dns import resolve
from network.http import check_url
from network.tcp import check_port, parse_ports, scan_ports
from network.validate import is_valid_host, is_valid_url, parse_port
from ega import main


def quiet(func, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()) as buffer:
        result = func(*args, **kwargs)
    return result, buffer.getvalue()


def addr_info(family, address):
    return (family, socket.SOCK_STREAM, 6, "", (address, 0))


def fake_response(status=200, url="http://example.com/", headers=None):
    response = mock.MagicMock()
    response.status = status
    response.geturl.return_value = url
    response.headers = headers if headers is not None else {}
    response.__enter__.return_value = response
    return response


class ValidateTest(unittest.TestCase):
    def test_parse_port(self):
        self.assertEqual(parse_port("443"), 443)
        self.assertEqual(parse_port(80), 80)

    def test_parse_port_rejects_bad_values(self):
        for value in ("abc", 0, 70000, None, "-1"):
            with self.assertRaises(ValueError):
                parse_port(value)

    def test_is_valid_host(self):
        self.assertTrue(is_valid_host("example.com"))
        self.assertFalse(is_valid_host("-n"))
        self.assertFalse(is_valid_host("host; rm -rf /"))

    def test_is_valid_url_allows_only_http(self):
        self.assertTrue(is_valid_url("http://example.com"))
        self.assertTrue(is_valid_url("https://example.com:8443/path"))
        self.assertFalse(is_valid_url("file:///etc/passwd"))
        self.assertFalse(is_valid_url("ftp://example.com"))
        self.assertFalse(is_valid_url("http://"))


class DnsTest(unittest.TestCase):
    def test_resolve_deduplicates_and_labels(self):
        infos = [
            addr_info(socket.AF_INET, "93.184.216.34"),
            addr_info(socket.AF_INET, "93.184.216.34"),
            addr_info(socket.AF_INET6, "2606:2800::1"),
        ]
        with mock.patch.object(dns_module.socket, "getaddrinfo", return_value=infos):
            self.assertEqual(
                resolve("example.com"),
                [("IPv4", "93.184.216.34"), ("IPv6", "2606:2800::1")],
            )


class AddressTest(unittest.TestCase):
    def test_local_addresses_loopback_last(self):
        infos = [
            addr_info(socket.AF_INET, "192.168.1.10"),
            addr_info(socket.AF_INET, "127.0.0.1"),
        ]
        with mock.patch.object(address_module.socket, "getaddrinfo", return_value=infos):
            self.assertEqual(local_addresses(), ["192.168.1.10", "127.0.0.1"])

    def test_local_addresses_fallback(self):
        with mock.patch.object(
            address_module.socket, "getaddrinfo", side_effect=OSError("no dns")
        ):
            self.assertEqual(local_addresses(), ["127.0.0.1"])

    def test_public_ip(self):
        response = fake_response()
        response.read.return_value = b"203.0.113.7\n"
        with mock.patch.object(address_module, "urlopen", return_value=response):
            self.assertEqual(public_ip(), "203.0.113.7")


class TcpTest(unittest.TestCase):
    def test_check_port_open(self):
        connection = mock.MagicMock()
        connection.__enter__.return_value = connection
        with mock.patch.object(
            tcp_module.socket, "create_connection", return_value=connection
        ):
            is_open, elapsed = check_port("example.com", 443)
        self.assertTrue(is_open)
        self.assertGreaterEqual(elapsed, 0)

    def test_check_port_closed(self):
        with mock.patch.object(
            tcp_module.socket, "create_connection", side_effect=OSError("refused")
        ):
            is_open, _ = check_port("example.com", 443)
        self.assertFalse(is_open)

    def test_scan_ports_collects_open(self):
        def fake_check(host, port, timeout=tcp_module.TIMEOUT):
            return port in (22, 443), 0.0

        with mock.patch.object(tcp_module, "check_port", side_effect=fake_check):
            self.assertEqual(scan_ports("example.com", [22, 80, 443]), [22, 443])

    def test_parse_ports(self):
        self.assertEqual(parse_ports("22,80,443"), [22, 80, 443])
        self.assertEqual(parse_ports("80-82"), [80, 81, 82])
        self.assertEqual(parse_ports(None)[0], 1)
        self.assertEqual(len(parse_ports(None)), 1024)

    def test_parse_ports_rejects_bad_input(self):
        for spec in ("0", "70000", "abc", "", "1-99999"):
            with self.assertRaises(ValueError):
                parse_ports(spec)


class HttpTest(unittest.TestCase):
    def test_check_url_ok(self):
        response = fake_response(status=200, url="https://example.com/final",
                                 headers={"Server": "nginx"})
        with mock.patch.object(http_module, "urlopen", return_value=response):
            result = check_url("https://example.com")
        self.assertEqual(result["status"], 200)
        self.assertEqual(result["final_url"], "https://example.com/final")
        self.assertEqual(result["server"], "nginx")
        self.assertIsNone(result["error"])

    def test_check_url_http_error(self):
        headers = email.message.Message()
        headers["Server"] = "test"
        error = HTTPError("https://example.com", 404, "Not Found", headers, None)
        with mock.patch.object(http_module, "urlopen", side_effect=error):
            result = check_url("https://example.com")
        self.assertEqual(result["status"], 404)
        self.assertIsNone(result["error"])

    def test_check_url_network_error(self):
        with mock.patch.object(http_module, "urlopen", side_effect=URLError("no route")):
            result = check_url("https://example.com")
        self.assertIsNone(result["status"])
        self.assertIn("no route", result["error"])


class MainDispatchTest(unittest.TestCase):
    def test_no_args_shows_usage(self):
        code, output = quiet(main, [])
        self.assertEqual(code, 1)
        self.assertIn("Usage:", output)

    def test_unknown_command(self):
        code, output = quiet(main, ["nope"])
        self.assertEqual(code, 1)
        self.assertIn("Unknown command: nope", output)

    def test_port_requires_valid_port(self):
        code, output = quiet(main, ["port", "example.com", "abc"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid port", output)

    def test_dns_requires_host(self):
        code, output = quiet(main, ["dns"])
        self.assertEqual(code, 1)
        self.assertIn("Usage:", output)

    def test_http_rejects_non_http_url(self):
        code, output = quiet(main, ["http", "file:///etc/passwd"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid URL", output)

    def test_scan_rejects_bad_range(self):
        code, output = quiet(main, ["scan", "example.com", "abc"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid port range", output)


if __name__ == "__main__":
    unittest.main()
