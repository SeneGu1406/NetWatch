from enum import Enum
from app.connectivity import ConnectivityResult


class ConnectivityStatus(Enum):

    HEALTHY = "HEALTHY"
    LAN_FAILURE = "LAN_FAILURE"
    INTERNET_FAILURE = "INTERNET_FAILURE"
    DNS_FAILURE = "DNS_FAILURE"
    HTTPS_FAILURE = "HTTPS_FAILURE"
    DEGRADED = "DEGRADED"
    UNKNOWN = "UNKNOWN"


def classify_connectivity(
    result: ConnectivityResult
) -> ConnectivityStatus:


    if (
        result.gateway is True
        and result.internet_ping is True
        and result.dns is True
        and result.https is True
    ):
        return ConnectivityStatus.HEALTHY
    
    if (
        result.gateway is False
        and result.internet_ping is False
        and result.dns is False
        and result.https is False
    ):
        return ConnectivityStatus.LAN_FAILURE

    if (
        result.gateway is True
        and result.internet_ping is False
        and result.dns is False
        and result.https is False
    ):
        return ConnectivityStatus.INTERNET_FAILURE

    if (
        result.gateway is True
        and result.internet_ping is True
        and result.dns is False
        and result.https is False
    ):
        return ConnectivityStatus.DNS_FAILURE

    if (
        result.gateway is True
        and result.internet_ping is True
        and result.dns is True
        and result.https is False
    ):
        return ConnectivityStatus.HTTPS_FAILURE

    if (
    result.internet_ping is True
    or result.https is True
    ):
        return ConnectivityStatus.DEGRADED

    return ConnectivityStatus.UNKNOWN