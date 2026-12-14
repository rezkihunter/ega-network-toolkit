"""Tests for traceroute, whois, subnet, banner, and speedtest (v1.2.0)."""

import contextlib
import io
import unittest
from unittest import mock

from network import banner as banner_module
from network import speedtest as speedtest_module
from network import traceroute as traceroute_module
from network import whois as whois_module
from network.banner import grab_banner
from network.speedtest import measure_download, measure_upload, speedtest
from network.subnet import parse_subnet
from network.traceroute import traceroute
from network.whois import whois
from ega import main


def quiet(func, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()) as buffer:
        result = func(*args, **kwargs)
    return result, buffer.getvalue()


class FakeSocket:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def settimeout(self, timeout):
        pass

    def sendall(self, data):
        self.sent.append(data)

    def recv(self, size):
        return self.chunks.pop(0) if self.chunks else b""


class FakeHTTPResponse:
    def __init__(self, chunks):
        self.chunks = list(chunks)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, size=-1):
        return self.chunks.pop(0) if self.chunks else b""


class SubnetTest(unittest.TestCase):
    def test_ipv4_cidr_with_host_bits_set(self):
        info = parse_subnet("192.168.1.10/24")
        self.assertEqual(info["network"], "192.168.1.0")
        self.assertEqual(info["broadcast"], "192.168.1.255")
        self.assertEqual(info["netmask"], "255.255.255.0")
        self.assertEqual(info["total_addresses"], 256)
        self.assertEqual(info["usable_hosts"], 254)
        self.assertEqual(info["first_host"], "192.168.1.1")
        self.assertEqual(info["last_host"], "192.168.1.254")
        self.assertTrue(info["is_private"])

    def test_dotted_netmask_and_two_arg_form(self):
        self.assertEqual(
            parse_subnet("192.168.1.10/255.255.255.0")["prefixlen"], 24
        )
        info = parse_subnet("10.0.0.5", "255.0.0.0")
        self.assertEqual(info["prefixlen"], 8)
        self.assertEqual(info["usable_hosts"], 16_777_214)

    def test_point_to_point_and_host_routes(self):
        info = parse_subnet("10.0.0.0/31")
        self.assertEqual(info["usable_hosts"], 2)
        self.assertEqual(info["first_host"], "10.0.0.0")
        self.assertEqual(info["last_host"], "10.0.0.1")
        info = parse_subnet("10.0.0.5")
        self.assertEqual(info["prefixlen"], 32)
        self.assertEqual(info["usable_hosts"], 1)

    def test_ipv6_has_no_broadcast(self):
        info = parse_subnet("2001:db8::1/64")
        self.assertEqual(info["network"], "2001:db8::")
        self.assertEqual(info["netmask"], "ffff:ffff:ffff:ffff::")
        self.assertIsNone(info["broadcast"])
        self.assertEqual(info["total_addresses"], 2**64)

    def test_invalid_subnets(self):
        for spec in ("192.168.1.0/33", "999.1.1.1/24", "abc", "", "192.168.1.0/"):
            with self.assertRaises(ValueError, msg=spec):
                parse_subnet(spec)


class BannerTest(unittest.TestCase):
    def test_speak_first_service_needs_no_probe(self):
        sock = FakeSocket([b"SSH-2.0-OpenSSH_9.6\r\n"])
        with mock.patch.object(
            banner_module.socket, "create_connection", return_value=sock
        ):
            result = grab_banner("example.com", 22)
        self.assertIsNone(result["error"])
        self.assertTrue(result["banner"].startswith("SSH-2.0"))
        self.assertEqual(sock.sent, [])

    def test_http_port_gets_head_probe(self):
        sock = FakeSocket([b"HTTP/1.1 200 OK\r\nServer: nginx\r\n\r\n"])
        with mock.patch.object(
            banner_module.socket, "create_connection", return_value=sock
        ):
            result = grab_banner("example.com", 80)
        self.assertIn(b"HEAD / HTTP/1.0", sock.sent[0])
        self.assertIn("Server: nginx", result["banner"])

    def test_connection_error_is_reported_not_raised(self):
        with mock.patch.object(
            banner_module.socket,
            "create_connection",
            side_effect=OSError("refused"),
        ):
            result = grab_banner("example.com", 22)
        self.assertEqual(result["banner"], "")
        self.assertIn("refused", result["error"])


class WhoisTest(unittest.TestCase):
    def test_follows_iana_and_registrar_referrals(self):
        payloads = {
            "whois.iana.org": b"refer: whois.example.net\r\n",
            "whois.example.net": (
                b"Domain Name: EXAMPLE.COM\r\n"
                b"Registrar WHOIS Server: whois.registrar.test\r\n"
            ),
            "whois.registrar.test": b"Domain Name: EXAMPLE.COM\r\nRegistrant: Me\r\n",
        }
        queried = []

        def fake_connect(address, timeout=None):
            server = address[0]
            queried.append(server)
            return FakeSocket([payloads[server]])

        with mock.patch.object(
            whois_module.socket, "create_connection", side_effect=fake_connect
        ):
            text = whois("example.com")
        self.assertIn("Registrant: Me", text)
        self.assertEqual(
            queried,
            ["whois.iana.org", "whois.example.net", "whois.registrar.test"],
        )

    def test_invalid_query_rejected_before_socket(self):
        with mock.patch.object(whois_module.socket, "create_connection") as connect:
            with self.assertRaises(ValueError):
                whois("bad host!")
        connect.assert_not_called()


class TracerouteTest(unittest.TestCase):
    def test_runs_system_traceroute_and_reports_reached(self):
        result = mock.Mock(returncode=0, stdout=" 1  gateway\n 2  example.com", stderr="")
        with mock.patch.object(
            traceroute_module.subprocess, "run", return_value=result
        ) as run:
            ok, output = quiet(traceroute, "example.com", 20)
        self.assertTrue(ok)
        self.assertIn("REACHED", output)
        command = run.call_args[0][0]
        self.assertEqual(command[-1], "example.com")
        self.assertIn("20", command)

    def test_invalid_host_skips_subprocess(self):
        with mock.patch.object(traceroute_module.subprocess, "run") as run:
            ok, _ = quiet(traceroute, "bad host!")
        self.assertFalse(ok)
        run.assert_not_called()

    def test_invalid_max_hops_rejected(self):
        with self.assertRaises(ValueError):
            traceroute("example.com", 0)
        with self.assertRaises(ValueError):
            traceroute("example.com", 65)


class SpeedtestTest(unittest.TestCase):
    def fake_urlopen(self, captured):
        def fetch(request, timeout=None):
            url = request.full_url
            if "bytes=1000" in url:
                return FakeHTTPResponse([b"x" * 1000])
            if "__down" in url:
                return FakeHTTPResponse([b"x" * 600, b"y" * 400])
            captured.append(request)
            return FakeHTTPResponse([b"ok"])

        return fetch

    def test_measure_download_counts_bytes(self):
        with mock.patch.object(
            speedtest_module, "urlopen", side_effect=self.fake_urlopen([])
        ):
            result = measure_download(1000)
        self.assertIsNone(result["error"])
        self.assertEqual(result["bytes"], 1000)
        self.assertGreater(result["mbps"], 0)

    def test_measure_upload_sends_exact_size(self):
        captured = []
        with mock.patch.object(
            speedtest_module, "urlopen", side_effect=self.fake_urlopen(captured)
        ):
            result = measure_upload(100)
        self.assertIsNone(result["error"])
        self.assertEqual(result["bytes"], 100)
        self.assertEqual(len(captured[0].data), 100)
        self.assertEqual(captured[0].get_method(), "POST")

    def test_speedtest_aggregates_ping_down_up(self):
        with mock.patch.object(
            speedtest_module, "urlopen", side_effect=self.fake_urlopen([])
        ):
            result = speedtest(download_bytes=1000, upload_bytes=100)
        self.assertIsNotNone(result["ping_ms"])
        self.assertEqual(result["download"]["bytes"], 1000)
        self.assertEqual(result["upload"]["bytes"], 100)

    def test_oversized_transfer_rejected(self):
        with self.assertRaises(ValueError):
            measure_download(speedtest_module.MAX_DOWNLOAD_BYTES + 1)
        with self.assertRaises(ValueError):
            measure_upload(-1)


class CliFeaturesTest(unittest.TestCase):
    def test_subnet_command(self):
        code, output = quiet(main, ["subnet", "192.168.1.10/24"])
        self.assertEqual(code, 0)
        self.assertIn("Network:       192.168.1.0", output)
        self.assertIn("Broadcast:     192.168.1.255", output)

    def test_subnet_rejects_bad_input(self):
        code, output = quiet(main, ["subnet", "nope/33"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid subnet", output)

    def test_whois_rejects_invalid_host(self):
        code, output = quiet(main, ["whois", "bad host!"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid host", output)

    def test_banner_rejects_invalid_port(self):
        code, output = quiet(main, ["banner", "example.com", "abc"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid port", output)

    def test_traceroute_rejects_bad_hops(self):
        code, output = quiet(main, ["traceroute", "example.com", "999"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid max hops", output)

    def test_speedtest_rejects_bad_sizes(self):
        code, output = quiet(main, ["speedtest", "0"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid download size", output)
        code, output = quiet(main, ["speedtest", "10", "999"])
        self.assertEqual(code, 1)
        self.assertIn("Invalid upload size", output)


if __name__ == "__main__":
    unittest.main()
