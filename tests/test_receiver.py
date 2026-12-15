import unittest
import sqlite3
import socket

from unittest.mock import Mock, patch
from app.receiver import SyslogReceiver


class TestSyslogReceiver(unittest.TestCase):

    def test_receive_after_empty_socket(self):
        # Arrange
        database = Mock()

        receiver = SyslogReceiver(
            host="127.0.0.1",
            port=5514,
            allowed_ip="127.0.0.1",
            database=database
        )

        # Act
        with patch("app.receiver.socket.socket") as mock_socket:

            server = mock_socket.return_value.__enter__.return_value

            server.recvfrom.side_effect = [
                BlockingIOError(),
                (
                    b"<13>WAN1:DHCP renewing IP succeeded",
                    ("127.0.0.1", 12345)
                ),
                KeyboardInterrupt()
            ]

            with patch("app.receiver.time.sleep") as mock_sleep:
                receiver.start()

        # Assert
        self.assertEqual(server.recvfrom.call_count, 3)

        mock_sleep.assert_called_once_with(0.1)

        database.save_event.assert_called_once()

        event, source_ip = database.save_event.call_args.args
        self.assertEqual(event.event_type, "WAN_DHCP_RENEW")
        self.assertEqual(event.severity, "NOTICE")
        self.assertEqual(event.interface, "WAN1")
        self.assertIsNone(event.status)
        self.assertEqual(source_ip, "127.0.0.1")


    def test_ignores_unauthorized_ip(self):
        # Arrange
        database = Mock()

        receiver = SyslogReceiver(
            host="127.0.0.1",
            port=5514,
            allowed_ip="127.0.0.1",
            database=database
        )

        # Act
        with patch("app.receiver.socket.socket") as mock_socket:

            server = mock_socket.return_value.__enter__.return_value

            server.recvfrom.side_effect = [
            (
                b"<13>WAN2:DHCP getting IP succeeded",
                ("192.168.0.50", 12345)
            ),
            (
                b"<13>WAN1:DHCP renewing IP succeeded",
                ("127.0.0.1", 12345)
            ),
            KeyboardInterrupt()
            ]

            with patch("app.receiver.time.sleep") as mock_sleep:
                receiver.start()

        # Assert
        self.assertEqual(server.recvfrom.call_count, 3)

        mock_sleep.assert_not_called()

        database.save_event.assert_called_once()

        event, source_ip = database.save_event.call_args.args

        self.assertEqual(source_ip, "127.0.0.1")
        self.assertEqual(event.event_type, "WAN_DHCP_RENEW")
        self.assertEqual(event.interface, "WAN1")

    def test_continues_after_database_error(self):

        # Arrange
        database = Mock()

        database.save_event.side_effect = [
            sqlite3.OperationalError("database is locked"),
            None
        ]

        receiver = SyslogReceiver(
            host="127.0.0.1",
            port=5514,
            allowed_ip="127.0.0.1",
            database=database
        )

        # Act
        with patch("app.receiver.socket.socket") as mock_socket:

            server = mock_socket.return_value.__enter__.return_value

            server.recvfrom.side_effect = [
                (
                    b"<13>WAN2:DHCP getting IP succeeded",
                    ("127.0.0.1", 12345)
                ),
                (
                    b"<13>WAN1:DHCP renewing IP succeeded",
                    ("127.0.0.1", 12345)
                ),
                KeyboardInterrupt()
            ]

            with self.assertLogs(level="ERROR") as logs:
                receiver.start()

        # Assert
        self.assertEqual(server.recvfrom.call_count, 3)

        self.assertEqual(database.save_event.call_count, 2)

        first_event, first_ip = (
            database.save_event.call_args_list[0].args
        )

        second_event, second_ip = (
            database.save_event.call_args_list[1].args
        )

        self.assertEqual(first_event.event_type, "WAN_DHCP_ACQUIRE")
        self.assertEqual(first_event.interface, "WAN2")
        self.assertEqual(first_ip, "127.0.0.1")
        self.assertEqual(second_event.event_type, "WAN_DHCP_RENEW")
        self.assertEqual(second_event.interface, "WAN1")
        self.assertEqual(second_ip, "127.0.0.1")
        self.assertEqual(len(logs.output), 1)
        self.assertIn("Falha ao salvar evento no banco.", logs.output[0])


    def test_socket_configuration(self):

        # Arrange
        database = Mock()

        receiver = SyslogReceiver(
            host="127.0.0.1",
            port=5514,
            allowed_ip="127.0.0.1",
            database=database
        )

        # Act
        with patch("app.receiver.socket.socket") as mock_socket:

            server = mock_socket.return_value.__enter__.return_value

            server.recvfrom.side_effect = KeyboardInterrupt()

            receiver.start()

        # Assert
        mock_socket.assert_called_once_with(
            socket.AF_INET,
            socket.SOCK_DGRAM
        )

        server.bind.assert_called_once_with(
            ("127.0.0.1", 5514)
        )

        server.setblocking.assert_called_once_with(False)


if __name__ == "__main__":
    unittest.main()