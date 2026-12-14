import unittest
import subprocess
import socket
import urllib.error


from unittest import result
from unittest.mock import patch
from app.connectivity import (
    ping,
    PingExecutionError,
    check_dns,
    check_https,
    ConnectivityResult,
    ConnectivityMonitor
)


class TestConnectivity(unittest.TestCase):

    @patch("app.connectivity.subprocess.run")
    def test_ping_success(self, mock_run):

        mock_run.return_value = subprocess.CompletedProcess(
            args=["ping"],
            returncode=0,
            stdout=b"Reply from 127.0.0.1: bytes=32 time<1ms TTL=128",
            stderr=b""
        )

        result = ping("127.0.0.1")

        self.assertTrue(result)

    @patch("app.connectivity.subprocess.run")
    def test_ping_failure(self, mock_run):
        
        mock_run.return_value = subprocess.CompletedProcess(
            args=["ping"],
            returncode=1,
            stdout=b"Request timed out.",
            stderr=b""
        )
        
        result = ping("192.0.2.1")
        
        self.assertFalse(result)

    @patch("app.connectivity.subprocess.run")
    def test_ping_unreachable(self, mock_run):

        mock_run.return_value = subprocess.CompletedProcess(
            args=["ping"],
            returncode=0,
            stdout=b"Reply from 192.168.0.1: Destination host unreachable.",
            stderr=b""
        )

        result = ping("192.0.2.1")

        self.assertFalse(result)

    @patch("app.connectivity.subprocess.run")
    def test_ping_timeout(self, mock_run):

        mock_run.side_effect = subprocess.TimeoutExpired(
            cmd=["ping"],
            timeout=3
        )

        with self.assertRaises(PingExecutionError):

            ping("1.1.1.1")

    @patch("app.connectivity.subprocess.run")
    def test_ping_execution_error(self, mock_run):

        mock_run.side_effect = FileNotFoundError("Ping executable not found")

        with self.assertRaises(PingExecutionError):

            ping("1.1.1.1") 


    @patch("app.connectivity.subprocess.run")
    def test_ping_command_arguments(self, mock_run):

        # Arrange
        mock_run.return_value = subprocess.CompletedProcess(
            args=["ping"],
            returncode=0,
            stdout=b"Reply from 1.1.1.1: TTL=57",
            stderr=b""
        )

        # Act
        ping("1.1.1.1")

        # Assert
        mock_run.assert_called_once_with(
            [
                "ping",
                "-n",
                "1",
                "-w",
                "1000",
                "1.1.1.1"
            ],
            capture_output=True,
            timeout=3
        )


    @patch("app.connectivity.socket.getaddrinfo")
    def test_dns_success(self, mock_getaddrinfo):

        # Arrange
        mock_getaddrinfo.return_value = [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("192.0.2.10", 0)
            )
        ]

        # Act
        result = check_dns("example.com")

        # Assert
        self.assertTrue(result)


    @patch("app.connectivity.socket.getaddrinfo")
    def test_dns_empty_result(self, mock_getaddrinfo):

        # Arrange
        mock_getaddrinfo.return_value = []

        # Act
        result = check_dns("example.com")

        # Assert
        self.assertFalse(result)


    @patch("app.connectivity.socket.getaddrinfo")
    def test_dns_failure(self, mock_getaddrinfo):

        # Arrange
        mock_getaddrinfo.side_effect = socket.gaierror("DNS resolution failed")

        # Act
        result = check_dns("example.com")

        # Assert
        self.assertFalse(result)


    @patch("app.connectivity.socket.getaddrinfo")
    def test_dns_arguments(self, mock_getaddrinfo):

        # Arrange
        mock_getaddrinfo.return_value = [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("192.0.2.10", 0)
            )
        ]

        # Act
        check_dns("example.com")

        # Assert
        mock_getaddrinfo.assert_called_once_with(
            "example.com",
            None,
            family=socket.AF_INET,
            type=socket.SOCK_STREAM
        )


    @patch("app.connectivity.urllib.request.urlopen")
    def test_https_success(self, mock_urlopen):

        # Arrange
        mock_response = mock_urlopen.return_value.__enter__.return_value
        mock_response.status = 200

        # Act
        result = check_https("https://example.com")

        # Assert
        self.assertTrue(result)


    @patch("app.connectivity.urllib.request.urlopen")
    def test_https_no_content(self, mock_urlopen):

        # Arrange
        mock_response = mock_urlopen.return_value.__enter__.return_value
        mock_response.status = 204

        # Act
        result = check_https("https://example.com")

        # Assert
        self.assertTrue(result)


    @patch("app.connectivity.urllib.request.urlopen")
    def test_https_http_error(self, mock_urlopen):

        # Arrange
        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="https://example.com",
            code=404,
            msg="Not Found",
            hdrs=None,
            fp=None
        )

        # Act
        result = check_https("https://example.com")

        # Assert
        self.assertFalse(result)


    @patch("app.connectivity.urllib.request.urlopen")
    def test_https_connection_failure(self, mock_urlopen):

        # Arrange
        mock_urlopen.side_effect = urllib.error.URLError("Connection failed")

        # Act
        result = check_https("https://example.com")

        # Assert
        self.assertFalse(result)

    @patch("app.connectivity.urllib.request.urlopen")
    def test_https_timeout(self, mock_urlopen):

        # Arrange
        mock_urlopen.side_effect = TimeoutError("Request timed out")

        # Act
        result = check_https("https://example.com") 

        # Assert
        self.assertFalse(result)


    @patch("app.connectivity.urllib.request.urlopen")
    def test_https_arguments(self, mock_urlopen):

        # Arrange
        mock_response = mock_urlopen.return_value.__enter__.return_value
        mock_response.status = 200

        # Act
        check_https("https://example.com")

        # Assert
        mock_urlopen.assert_called_once_with(
            "https://example.com",
            timeout=5
        )


    @patch("app.connectivity.check_https")
    @patch("app.connectivity.check_dns")
    @patch("app.connectivity.ping")
    def test_monitor_all_success(
        self,
        mock_ping,
        mock_dns,
        mock_https
    ):

        # Arrange
        mock_ping.return_value = True
        mock_dns.return_value = True
        mock_https.return_value = True

        monitor = ConnectivityMonitor(
            gateway="127.0.0.1",
            ping_host="1.1.1.1",
            dns_host="example.com",
            https_url="https://example.com"
        )

        # Act
        result = monitor.check()

        # Assert
        self.assertTrue(result.gateway)
        self.assertTrue(result.internet_ping)
        self.assertTrue(result.dns)
        self.assertTrue(result.https)

    @patch("app.connectivity.check_https")
    @patch("app.connectivity.check_dns")
    @patch("app.connectivity.ping")
    def test_monitor_partial_failure(
        self,
        mock_ping,
        mock_dns,
        mock_https
    ):

        # Arrange
        mock_ping.side_effect = [True, False]
        mock_dns.return_value = False
        mock_https.return_value = False

        monitor = ConnectivityMonitor(
            gateway="127.0.0.1",
            ping_host="1.1.1.1",
            dns_host="example.com",
            https_url="https://example.com"
        )

        # Act
        result = monitor.check()

        # Assert
        self.assertTrue(result.gateway)
        self.assertFalse(result.internet_ping)
        self.assertFalse(result.dns)
        self.assertFalse(result.https)


    @patch("app.connectivity.check_https")
    @patch("app.connectivity.check_dns")
    @patch("app.connectivity.ping")
    def test_monitor_ping_execution_error(
        self,
        mock_ping,
        mock_dns,
        mock_https
    ):

        # Arrange
        mock_ping.side_effect = [
            PingExecutionError("Unable to execute ping"),
            True
        ]

        mock_dns.return_value = True
        mock_https.return_value = True

        monitor = ConnectivityMonitor(
            gateway="127.0.0.1",
            ping_host="1.1.1.1",
            dns_host="example.com",
            https_url="https://example.com"
        )

        # Act
        result = monitor.check()

        # Assert
        self.assertIsNone(result.gateway)
        self.assertTrue(result.internet_ping)
        self.assertTrue(result.dns)
        self.assertTrue(result.https)


    @patch("app.connectivity.check_https")
    @patch("app.connectivity.check_dns")
    @patch("app.connectivity.ping")
    def test_monitor_external_ping_execution_error(
        self,
        mock_ping,
        mock_dns,
        mock_https
    ):

        # Arrange
        mock_ping.side_effect = [
                    True,
                    PingExecutionError("Unable to execute ping")
                ]
        mock_dns.return_value = True
        mock_https.return_value = True

        monitor = ConnectivityMonitor(
                    gateway="127.0.0.1",
                    ping_host="1.1.1.1",
                    dns_host="example.com",
                    https_url="https://example.com"
                )
        # Act
        result = monitor.check()

        # Assert
        self.assertTrue(result.gateway)
        self.assertIsNone(result.internet_ping)
        self.assertTrue(result.dns)
        self.assertTrue(result.https)   

    @patch("app.connectivity.check_https")
    @patch("app.connectivity.check_dns")
    @patch("app.connectivity.ping")
    def test_monitor_both_ping_execution_errors(
        self,
        mock_ping,
        mock_dns,
        mock_https
    ):

        # Arrange
        mock_ping.side_effect = [
            PingExecutionError("Unable to execute ping"),
            PingExecutionError("Unable to execute ping")
            ]
        mock_dns.return_value = True
        mock_https.return_value = True
        
        monitor = ConnectivityMonitor(
                gateway="127.0.0.1",
                ping_host="1.1.1.1",
                dns_host="example.com",
                https_url="https://example.com"
                )

        # Act
        result = monitor.check()

        # Assert
        self.assertIsNone(result.gateway)
        self.assertIsNone(result.internet_ping) 
        self.assertTrue(result.dns)
        self.assertTrue(result.https)


    @patch("app.connectivity.check_https")
    @patch("app.connectivity.check_dns")
    @patch("app.connectivity.ping")
    def test_monitor_logs_ping_execution_error(
        self,
        mock_ping,
        mock_dns,
        mock_https
    ):

        # Arrange
        mock_ping.side_effect = [
            PingExecutionError("Unable to execute ping"),
            True
        ]

        mock_dns.return_value = True
        mock_https.return_value = True

        monitor = ConnectivityMonitor(
            gateway="127.0.0.1",
            ping_host="1.1.1.1",
            dns_host="example.com",
            https_url="https://example.com"
        )

        # Act
        with self.assertLogs(
            "app.connectivity",
            level="ERROR"
        ) as captured:

            result = monitor.check()

        # Assert
        self.assertIsNone(result.gateway)
        self.assertTrue(result.internet_ping)
        self.assertTrue(result.dns)
        self.assertTrue(result.https)

        self.assertEqual(len(captured.records), 1)

        self.assertIn(
            "127.0.0.1",
            captured.records[0].getMessage()
        )

        self.assertIn(
            "Unable to execute ping",
            captured.records[0].getMessage()
        )


if __name__ == "__main__":
    unittest.main()