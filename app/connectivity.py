import logging
import socket
import subprocess
import urllib.error
import urllib.request

from dataclasses import dataclass


logger = logging.getLogger(__name__)


class PingExecutionError(Exception):
    pass


def ping(host: str) -> bool:

    command = [
        "ping",
        "-n",
        "1",
        "-w",
        "1000",
        host
    ]

    try:

        result = subprocess.run(
            command,
            capture_output=True,
            timeout=3
        )

    except subprocess.TimeoutExpired as exc:

        raise PingExecutionError(
            f"Ping execution timed out for {host}"
        ) from exc

    except OSError as exc:

        raise PingExecutionError(
            f"Unable to execute ping for {host}"
        ) from exc

    return (
        result.returncode == 0
        and b"TTL=" in result.stdout.upper()
    )

def check_dns(host: str) -> bool:

    try:

        addresses = socket.getaddrinfo(
            host,
            None,
            family=socket.AF_INET,
            type=socket.SOCK_STREAM
        )

        return bool(addresses)

    except socket.gaierror:

        return False

def check_https(url: str) -> bool:

    try:

        with urllib.request.urlopen(
            url,
            timeout=5
        ) as response:

            return 200 <= response.status < 300

    except (
        urllib.error.URLError,
        TimeoutError,
        ConnectionError
    ):

        return False

@dataclass
class ConnectivityResult:

    gateway: bool | None
    internet_ping: bool | None
    dns: bool
    https: bool

class ConnectivityMonitor:

    def __init__(
        self,
        gateway: str,
        ping_host: str,
        dns_host: str,
        https_url: str
    ):

        self.gateway = gateway
        self.ping_host = ping_host
        self.dns_host = dns_host
        self.https_url = https_url


    def _safe_ping(self, host: str) -> bool | None:

        try:
            return ping(host)

        except PingExecutionError as exc:

            logger.exception(
                "Ping execution failed for %s: %s",
                host,
                exc
            )

            return None

    def check(self) -> ConnectivityResult:

        gateway = self._safe_ping(self.gateway)
        internet_ping = self._safe_ping(self.ping_host)
        dns = check_dns(self.dns_host)
        https = check_https(self.https_url)

        return ConnectivityResult(
            gateway=gateway,
            internet_ping=internet_ping,
            dns=dns,
            https=https
        )