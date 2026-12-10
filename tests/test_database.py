import unittest
import tempfile
import sqlite3

from pathlib import Path
from contextlib import closing

from app.database import Database
from app.parser import SyslogParser


class TestDatabase(unittest.TestCase):

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()

        self.addCleanup(self.temp_dir.cleanup)

        self.db_path = (
            Path(self.temp_dir.name) / "test.db"
        )

        self.database = Database(self.db_path)

        self.parser = SyslogParser()

    def query(self, sql):

        with closing(
            sqlite3.connect(self.db_path)
        ) as connection:

            return connection.execute(sql).fetchall()

    def test_initial_wan_status(self):

        result = self.query("""

            SELECT interface, status
            FROM wan_status
            ORDER BY interface

        """)

        self.assertEqual(result, [
            ("WAN1", "UNKNOWN"),
            ("WAN2", "UNKNOWN")
        ])

    def test_save_event(self):

        event = self.parser.parse(
            "<13> DHCP Server allocated IP address"
        )

        self.database.save_event(
            event,
            "127.0.0.1"
        )

        result = self.query("""

            SELECT event_type, severity
            FROM events

        """)

        self.assertEqual(result, [
            ("DHCP", "NOTICE")
        ])

    def test_update_wan_status(self):

        event = self.parser.parse(
            "<12> NetWatch Test: WAN1 is offline"
        )

        self.database.save_event(
            event,
            "127.0.0.1"
        )

        result = self.query("""

            SELECT status
            FROM wan_status
            WHERE interface = 'WAN1'

        """)

        self.assertEqual(result, [
            ("OFFLINE",)
        ])

    def test_repeated_status_preserves_last_change(self):

        event = self.parser.parse(
            "<12> NetWatch Test: WAN1 is offline"
        )

        first_time = "2026-12-10T15:00:00+00:00"
        second_time = "2026-12-10T15:05:00+00:00"

        self.database.save_event(
            event,
            "127.0.0.1",
            first_time
        )

        self.database.save_event(
            event,
            "127.0.0.1",
            second_time
        )

        result = self.query("""

            SELECT last_change
            FROM wan_status
            WHERE interface = 'WAN1'

        """)

        self.assertEqual(result, [
            (first_time,)
        ])

        count = self.query(
            "SELECT COUNT(*) FROM events"
        )

        self.assertEqual(count, [(2,)])


if __name__ == "__main__":

    unittest.main()