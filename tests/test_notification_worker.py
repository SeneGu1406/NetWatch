import unittest
import sqlite3
import threading

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch

from app.database import Database
from app.connectivity import ConnectivityResult
from app.classifier import ConnectivityStatus
from app.email_notifier import EmailNotifier
from app.notification_worker import NotificationWorker


class TestNotificationWorker(unittest.TestCase):

    def setUp(self):

        temporary_directory = TemporaryDirectory()

        self.addCleanup(temporary_directory.cleanup)

        self.db_path = (
            Path(temporary_directory.name) / "test.db"
        )

        self.database = Database(self.db_path)

        self.notifier = Mock(spec=EmailNotifier)

        self.worker = NotificationWorker(
            self.database,
            self.notifier
        )

    def query(self, sql):

        with closing(
            sqlite3.connect(self.db_path)
        ) as connection:

            return connection.execute(sql).fetchall()

    def create_incident(self):

        failure = ConnectivityResult(
            gateway=True,
            internet_ping=False,
            dns=False,
            https=False
        )

        healthy = ConnectivityResult(
            gateway=True,
            internet_ping=True,
            dns=True,
            https=True
        )

        cases = [
            (
                failure,
                ConnectivityStatus.INTERNET_FAILURE,
                "2025-01-01T00:00:00+00:00"
            ),
            (
                failure,
                ConnectivityStatus.INTERNET_FAILURE,
                "2025-01-01T00:00:10+00:00"
            ),
            (
                healthy,
                ConnectivityStatus.HEALTHY,
                "2025-01-01T00:00:20+00:00"
            ),
            (
                healthy,
                ConnectivityStatus.HEALTHY,
                "2025-01-01T00:00:30+00:00"
            )
        ]

        for result, status, checked_at in cases:

            self.database.save_connectivity_check(
                result,
                status,
                checked_at
            )

    def test_empty_queue(self):

        processed = self.worker.run_once()

        self.assertFalse(processed)

        self.notifier.send.assert_not_called()

    def test_sends_notifications_in_order(self):

        self.create_incident()

        self.assertTrue(self.worker.run_once())

        self.assertTrue(self.worker.run_once())

        self.assertFalse(self.worker.run_once())

        self.assertEqual(
            self.notifier.send.call_count,
            2
        )

        first_subject, first_body = (
            self.notifier.send.call_args_list[0].args
        )

        second_subject, second_body = (
            self.notifier.send.call_args_list[1].args
        )

        self.assertIn(
            "Falha de conectividade",
            first_subject
        )

        self.assertIn(
            "Conectividade restabelecida",
            second_subject
        )

        self.assertIn(
            "Duração: 20.00 segundos",
            second_body
        )

        rows = self.query("""
            SELECT
                transition,
                sent_at IS NOT NULL,
                attempt_count
            FROM notification_outbox
            ORDER BY id
        """)

        self.assertEqual(
            rows,
            [
                ("OPENED", 1, 1),
                ("RECOVERED", 1, 1)
            ]
        )

    def test_retries_notification_after_restart(self):

        self.create_incident()

        self.notifier.send.side_effect = [
            OSError("SMTP unavailable"),
            None,
            None
        ]

        now = datetime(
            2025, 1, 1, 0, 1,
            tzinfo=timezone.utc
        )

        with patch(
            "app.database.datetime",
            wraps=datetime
        ) as database_clock:

            with patch(
                "app.notification_worker.datetime",
                wraps=datetime
            ) as worker_clock:

                database_clock.now.return_value = now
                worker_clock.now.return_value = now

                with self.assertLogs(
                    "app.notification_worker",
                    level="WARNING"
                ):

                    self.assertTrue(
                        self.worker.run_once()
                    )

                rows = self.query("""
                    SELECT
                        sent_at,
                        attempt_count,
                        next_attempt_at,
                        last_error
                    FROM notification_outbox
                    WHERE transition = 'OPENED'
                """)

                sent_at, attempts, retry_at, error = rows[0]

                self.assertIsNone(sent_at)
                self.assertEqual(attempts, 1)

                self.assertEqual(
                    retry_at,
                    (
                        now + timedelta(seconds=60)
                    ).isoformat()
                )

                self.assertIn(
                    "SMTP unavailable",
                    error
                )

                # Avança o relógio em 30 segundos
                database_clock.now.return_value = (
                    now + timedelta(seconds=30)
                )

                self.assertFalse(
                    self.worker.run_once()
                )

                self.notifier.send.assert_called_once()

                # Simula uma reinicialização
                database = Database(self.db_path)

                worker = NotificationWorker(
                    database,
                    self.notifier
                )

                # Avança até o horário da nova tentativa
                database_clock.now.return_value = (
                    now + timedelta(seconds=60)
                )

                self.assertTrue(worker.run_once())
                self.assertTrue(worker.run_once())
                self.assertFalse(worker.run_once())

        rows = self.query("""
            SELECT
                transition,
                attempt_count,
                sent_at IS NOT NULL,
                last_error
            FROM notification_outbox
            ORDER BY id
        """)

        self.assertEqual(
            rows,
            [
                ("OPENED", 2, 1, None),
                ("RECOVERED", 1, 1, None)
            ]
        )

        self.assertEqual(
            self.notifier.send.call_count,
            3
        )

    def test_run_continues_after_exception(self):

        stop_event = Mock(spec=threading.Event)

        stop_event.is_set.side_effect = [
            False,
            False
        ]

        stop_event.wait.side_effect = [
            False,
            True
        ]

        with patch.object(
            self.worker,
            "run_once"
        ) as mock_run_once:

            mock_run_once.side_effect = [
                RuntimeError("Unexpected error"),
                False
            ]

            with self.assertLogs(
                "app.notification_worker",
                level="ERROR"
            ):

                self.worker.run(
                    stop_event,
                    interval=5
                )

        self.assertEqual(
            mock_run_once.call_count,
            2
        )

        self.assertEqual(
            stop_event.wait.call_count,
            2
        )

if __name__ == "__main__":
    unittest.main()