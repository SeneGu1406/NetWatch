import unittest

from app.parser import SyslogParser


class TestSyslogParser(unittest.TestCase):

    def setUp(self):

        self.parser = SyslogParser()

    def test_wan_offline(self):

        message = "<12> NetWatch Test: WAN1 is offline"

        event = self.parser.parse(message)

        self.assertEqual(event.interface, "WAN1")
        self.assertEqual(event.status, "OFFLINE")
        self.assertEqual(event.severity, "WARNING")
        self.assertEqual(event.event_type, "WAN_STATUS")

    def test_wan_online(self):

        message = "<13> NetWatch Test: WAN2 is online"

        event = self.parser.parse(message)

        self.assertEqual(event.interface, "WAN2")
        self.assertEqual(event.status, "ONLINE")
        self.assertEqual(event.severity, "NOTICE")
        self.assertEqual(event.event_type, "WAN_STATUS")

    def test_dhcp_event(self):

        message = (
            "<13> DHCP Server allocated IP address"
        )

        event = self.parser.parse(message)

        self.assertEqual(event.event_type, "DHCP")
        self.assertIsNone(event.interface)
        self.assertIsNone(event.status)

    def test_unknown_message(self):

        message = "Mensagem desconhecida"

        event = self.parser.parse(message)

        self.assertEqual(event.event_type, "GENERAL")
        self.assertEqual(event.severity, "UNKNOWN")
        self.assertIsNone(event.status)

    def test_invalid_priority(self):

        event = self.parser.parse("<999> Test")

        self.assertEqual(event.severity, "UNKNOWN")

    def test_unconfirmed_wan_message(self):

        event = self.parser.parse(
            "<12> WAN1 is offline"
        )

        self.assertEqual(event.event_type, "GENERAL")
        self.assertIsNone(event.status)

    def test_wan_dhcp_renew(self):

        message = (
            "<13> WAN1:DHCP renewing IP succeeded, "
            "and IP addr:192.168.15.6, "
            "mask:255.255.255.0, "
            "gateway:192.168.15.1."
        )

        event = self.parser.parse(message)

        self.assertEqual(event.event_type, "WAN_DHCP_RENEW")
        self.assertEqual(event.interface, "WAN1")
        self.assertEqual(event.severity, "NOTICE")
        self.assertIsNone(event.status)

    def test_wan_dhcp_release(self):

        message = (
            "<13> WAN2:DHCP releasing IP address "
            "192.168.1.2 succeeded."
        )

        event = self.parser.parse(message)

        self.assertEqual(event.event_type, "WAN_DHCP_RELEASE")
        self.assertEqual(event.interface, "WAN2")
        self.assertEqual(event.severity, "NOTICE")
        self.assertIsNone(event.status)

    def test_wan_dhcp_acquire(self):

        message = (
            "<13> WAN2:DHCP getting IP succeeded, "
            "and IP addr:192.168.1.2, "
            "mask:255.255.255.0, "
            "gateway:192.168.1.1."
        )

        event = self.parser.parse(message)

        self.assertEqual(event.event_type, "WAN_DHCP_ACQUIRE")
        self.assertEqual(event.interface, "WAN2")
        self.assertEqual(event.severity, "NOTICE")
        self.assertIsNone(event.status)

    def test_wan_dhcp_timeout(self):

        message = (
            "<13> WAN1:DHCP send DHCP-DISCOVERY timeout."
        )

        event = self.parser.parse(message)

        self.assertEqual(event.event_type, "WAN_DHCP_TIMEOUT")
        self.assertEqual(event.interface, "WAN1")
        self.assertEqual(event.severity, "NOTICE")
        self.assertIsNone(event.status)

if __name__ == "__main__":

    unittest.main()