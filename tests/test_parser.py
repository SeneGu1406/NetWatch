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


if __name__ == "__main__":

    unittest.main()