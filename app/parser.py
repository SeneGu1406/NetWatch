import re

from dataclasses import dataclass


SEVERITIES = {
    0: "EMERGENCY",
    1: "ALERT",
    2: "CRITICAL",
    3: "ERROR",
    4: "WARNING",
    5: "NOTICE",
    6: "INFORMATIONAL",
    7: "DEBUG"
}


@dataclass
class SyslogEvent:

    severity: str
    event_type: str
    interface: str | None
    status: str | None
    raw_message: str


class SyslogParser:

    def parse(self, message: str) -> SyslogEvent:

        severity = "UNKNOWN"
        event_type = "GENERAL"
        interface = None
        status = None

        priority_match = re.match(
            r"^<(\d{1,3})>",
            message
        )

        if priority_match:

            priority = int(priority_match.group(1))

            if 0 <= priority <= 191:
                severity = SEVERITIES[priority % 8]

        body = re.sub(
            r"^<\d{1,3}>\s*",
            "",
            message
        ).strip()

        wan_match = re.fullmatch(
            r"NetWatch Test:\s*(WAN[12])\s+is\s+(online|offline)",
            body,
            re.IGNORECASE
        )

        if wan_match:

            event_type = "WAN_STATUS"
            interface = wan_match.group(1).upper()
            status = wan_match.group(2).upper()

        elif "dhcp server allocated ip address" in body.lower():

            event_type = "DHCP"
        else:

            wan_dhcp_match = re.search(
                r"\b(WAN[12]):DHCP\s+"
                r"(renewing IP succeeded|"
                r"releasing IP address "
                r"\d{1,3}(?:\.\d{1,3}){3} succeeded|"
                r"getting IP succeeded|"
                r"send DHCP-DISCOVERY timeout)\b",
                body,
                re.IGNORECASE
            )

            if wan_dhcp_match:

                interface = wan_dhcp_match.group(1).upper()

                action = wan_dhcp_match.group(2).lower()

                if action.startswith("renewing"):

                    event_type = "WAN_DHCP_RENEW"

                elif action.startswith("releasing"):

                    event_type = "WAN_DHCP_RELEASE"

                elif action.startswith("getting"):

                    event_type = "WAN_DHCP_ACQUIRE"

                elif action.startswith("send"):

                    event_type = "WAN_DHCP_TIMEOUT"

        return SyslogEvent(
            severity=severity,
            event_type=event_type,
            interface=interface,
            status=status,
            raw_message=message
        )