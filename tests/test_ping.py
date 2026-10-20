import contextlib
import io
import unittest
from unittest import mock

from network import ping as ping_module
from network.ping import count_flag, is_valid_host, ping


def quiet(func, *args):
    with contextlib.redirect_stdout(io.StringIO()):
        return func(*args)


class CountFlagTest(unittest.TestCase):
    def test_windows(self):
        with mock.patch.object(ping_module.os, "name", "nt"):
            self.assertEqual(count_flag(), "-n")

    def test_linux(self):
        with mock.patch.object(ping_module.os, "name", "posix"):
            self.assertEqual(count_flag(), "-c")


class HostValidationTest(unittest.TestCase):
    def test_accepts_hostname_and_ip(self):
        self.assertTrue(is_valid_host("example.com"))
        self.assertTrue(is_valid_host("192.168.1.1"))
        self.assertTrue(is_valid_host("::1"))

    def test_rejects_blank_and_flags(self):
        self.assertFalse(is_valid_host(""))
        self.assertFalse(is_valid_host("-n"))
        self.assertFalse(is_valid_host("host; rm -rf /"))


class PingTest(unittest.TestCase):
    def _run(self, returncode):
        result = mock.Mock(returncode=returncode, stdout="reply", stderr="")
        with mock.patch.object(ping_module.subprocess, "run", return_value=result) as run:
            return quiet(ping, "example.com"), run

    def test_online_when_returncode_zero(self):
        online, run = self._run(0)
        self.assertTrue(online)
        self.assertEqual(run.call_args[0][0][2], "4")

    def test_offline_when_returncode_nonzero(self):
        online, _ = self._run(1)
        self.assertFalse(online)

    def test_invalid_host_skips_subprocess(self):
        with mock.patch.object(ping_module.subprocess, "run") as run:
            self.assertFalse(quiet(ping, "-n"))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
