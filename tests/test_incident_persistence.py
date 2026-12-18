import unittest
import sqlite3

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from unittest.mock import Mock

from app.database import Database
from app.connectivity import (
    ConnectivityMonitor,
    ConnectivityResult
)
from app.classifier import ConnectivityStatus
from app.incidents import IncidentTransition
from app.continuous_monitor import ContinuousMonitor


class TestIncidentPersistence(unittest.TestCase):

    def setUp(self):

        temporary_directory = TemporaryDirectory()

        self.addCleanup(temporary_directory.cleanup)

        self.db_path = (
            Path(temporary_directory.name)
            / "test.db"
        )

        self.database = Database(self.db_path)

        self.failure = ConnectivityResult(
            gateway=True,
            internet_ping=False,
            dns=False,
            https=False
        )

        self.healthy = ConnectivityResult(
            gateway=True,
            internet_ping=True,
            dns=True,
            https=True
        )

    def query(self, sql):

        with closing(
            sqlite3.connect(self.db_path)
        ) as connection:

            return connection.execute(sql).fetchall()

    def test_saves_connectivity_check(self):

        result = ConnectivityResult(
            gateway=None,
            internet_ping=False,
            dns=False,
            https=False
        )

        self.database.save_connectivity_check(
            result,
            ConnectivityStatus.UNKNOWN
        )

        rows = self.query("""
            SELECT
                gateway,
                internet_ping,
                dns,
                https,
                status
            FROM connectivity_checks
        """)

        self.assertEqual(
            rows,
            [(None, 0, 0, 0, "UNKNOWN")]
        )

    def test_incident_survives_restart(self):

        self.database.save_connectivity_check(
            self.failure,
            ConnectivityStatus.INTERNET_FAILURE
        )

        transition = self.database.save_connectivity_check(
            self.failure,
            ConnectivityStatus.INTERNET_FAILURE
        )

        self.assertEqual(
            transition,
            IncidentTransition.OPENED
        )

        # Simula uma reinicialização
        self.database = Database(self.db_path)

        transition = self.database.save_connectivity_check(
            self.failure,
            ConnectivityStatus.INTERNET_FAILURE
        )

        self.assertIsNone(transition)

        self.database.save_connectivity_check(
            self.healthy,
            ConnectivityStatus.HEALTHY
        )

        transition = self.database.save_connectivity_check(
            self.healthy,
            ConnectivityStatus.HEALTHY
        )

        self.assertEqual(
            transition,
            IncidentTransition.RECOVERED
        )

        incidents = self.query("""
            SELECT id, opening_status, recovered_at
            FROM connectivity_incidents
        """)

        self.assertEqual(len(incidents), 1)

        self.assertEqual(
            incidents[0][1],
            "INTERNET_FAILURE"
        )

        self.assertIsNotNone(incidents[0][2])

        notifications = self.query("""
            SELECT incident_id, transition
            FROM notification_outbox
            ORDER BY id
        """)

        self.assertEqual(
            notifications,
            [
                (incidents[0][0], "OPENED"),
                (incidents[0][0], "RECOVERED")
            ]
        )

    def test_rolls_back_after_notification_error(self):

        self.database.save_connectivity_check(
            self.failure,
            ConnectivityStatus.INTERNET_FAILURE
        )

        with closing(
            sqlite3.connect(self.db_path)
        ) as connection, connection:

            connection.execute("""
                CREATE TRIGGER reject_notification
                BEFORE INSERT ON notification_outbox
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Simulated notification error'
                    );
                END;
            """)

        with self.assertRaises(sqlite3.IntegrityError):

            self.database.save_connectivity_check(
                self.failure,
                ConnectivityStatus.INTERNET_FAILURE
            )

        checks = self.query("""
            SELECT COUNT(*)
            FROM connectivity_checks
        """)

        incidents = self.query("""
            SELECT COUNT(*)
            FROM connectivity_incidents
        """)

        notifications = self.query("""
            SELECT COUNT(*)
            FROM notification_outbox
        """)

        state = self.query("""
            SELECT
                active_incident_id,
                failure_count,
                healthy_count
            FROM connectivity_state
            WHERE id = 1
        """)

        self.assertEqual(checks, [(1,)])
        self.assertEqual(incidents, [(0,)])
        self.assertEqual(notifications, [(0,)])
        self.assertEqual(state, [(None, 1, 0)])

    def test_continuous_monitor_persists_check(self):

        monitor = Mock(spec=ConnectivityMonitor)

        monitor.check.return_value = self.healthy

        continuous = ContinuousMonitor(
            monitor,
            self.database
        )

        status = continuous.run_once()

        self.assertEqual(
            status,
            ConnectivityStatus.HEALTHY
        )

        monitor.check.assert_called_once_with()

        rows = self.query("""
            SELECT status
            FROM connectivity_checks
        """)

        self.assertEqual(rows, [("HEALTHY",)])

if __name__ == "__main__":
    unittest.main()