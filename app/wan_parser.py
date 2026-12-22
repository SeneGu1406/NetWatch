import re
import json

from enum import Enum
from dataclasses import dataclass


class WanStatus(Enum):

    ONLINE = "ONLINE"
    LINK_DOWN = "LINK_DOWN"
    PARAMETERS_FAILURE = "PARAMETERS_FAILURE"
    DETECTION_FAILURE = "DETECTION_FAILURE"
    DNS_FAILURE = "DNS_FAILURE"
    PORT_DISABLED = "PORT_DISABLED"
    DETECTION_DISABLED = "DETECTION_DISABLED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class WanObservation:

    interface: str
    status: WanStatus
    raw_status: str


class WanParseError(ValueError):
    pass

STATUS_MAP = {
    "wanconn_ok": WanStatus.ONLINE,
    "wanconn_fail_phy": WanStatus.LINK_DOWN,
    "wanconn_fail_dial": WanStatus.PARAMETERS_FAILURE,
    "wanconn_fail_icmp": WanStatus.DETECTION_FAILURE,
    "wanconn_fail_dns": WanStatus.DNS_FAILURE,
    "wanconn_fail_pdis": WanStatus.PORT_DISABLED
}

def _read_array(html: str, name: str) -> list:

    match = re.search(
        rf"\bvar\s+{re.escape(name)}"
        rf"\s*=\s*new\s+Array\s*\((.*?)\)\s*;",
        html,
        re.DOTALL
    )

    if match is None:

        raise WanParseError(
            f"Missing array: {name}"
        )

    try:

        return json.loads(
            "[" + match.group(1) + "]"
        )

    except json.JSONDecodeError as exc:

        raise WanParseError(
            f"Invalid array: {name}"
        ) from exc

def parse_online_detection(
    html: str
) -> dict[str, WanObservation]:

    metadata = _read_array(
        html,
        "diaOnlinePara"
    )

    data = _read_array(
        html,
        "diaOnlineListPara"
    )

    if len(metadata) < 2 or metadata[:2] != [2, 9]:

        raise WanParseError(
            "Unexpected WAN layout"
        )

    if len(data) != 20 or data[-2:] != [0, 0]:

        raise WanParseError(
            "Unexpected WAN data"
        )

    observations = {}

    for index in range(2):

        offset = index * 9

        interface, mode, _, _, raw_status = (
            data[offset:offset + 5]
        )

        if not all(
            isinstance(value, str)
            for value in (interface, mode, raw_status)
        ):

            raise WanParseError("Invalid WAN fields")

        interface = interface.upper()

        if (
            interface not in ("WAN1", "WAN2")
            or interface in observations
        ):

            raise WanParseError(
                "Invalid WAN interface"
            )

        if mode == "disable":

            status = WanStatus.DETECTION_DISABLED

        elif mode in ("enableauto", "enablemanual"):

            status = STATUS_MAP.get(
                raw_status,
                WanStatus.UNKNOWN
            )

        else:

            status = WanStatus.UNKNOWN

        observations[interface] = WanObservation(
            interface=interface,
            status=status,
            raw_status=raw_status
        )

    return observations