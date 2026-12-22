import sqlite3
import unittest

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from app.classifier import ConnectivityStatus
from app.connectivity import ConnectivityResult
from app.database import Database
from app.incidents import IncidentTransition
from app.notification_worker import NotificationWorker
from app.wan_parser import WanObservation, WanStatus


class TestWanPersistence(unittest.TestCase):

    def setUp(self):
        temporary_directory = TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.db_path = Path(temporary_directory.name) / "test.db"
        self.database = Database(self.db_path)

    def query(self, sql):
        with closing(sqlite3.connect(self.db_path)) as connection:
            return connection.execute(sql).fetchall()

    def observations(self, wan1, wan2=WanStatus.ONLINE):
        return {
            "WAN1": WanObservation("WAN1", wan1, "raw-test-1"),
            "WAN2": WanObservation("WAN2", wan2, "raw-test-2")
        }

    def record(self, wan1, wan2=WanStatus.ONLINE):
        return self.database.save_wan_checks(self.observations(wan1, wan2))

    def test_persists_both_wan_observations(self):
        self.record(WanStatus.PARAMETERS_FAILURE)
        self.assertEqual(self.query("""
            SELECT interface, status, raw_status, query_error
            FROM wan_checks ORDER BY id
        """), [
            ("WAN1", "PARAMETERS_FAILURE", "raw-test-1", None),
            ("WAN2", "ONLINE", "raw-test-2", None)
        ])
        self.assertEqual(self.query("SELECT COUNT(*) FROM connectivity_incidents"), [(0,)])

    def test_independent_wan_incidents_and_recovery(self):
        failure = WanStatus.PARAMETERS_FAILURE
        self.assertEqual(self.record(failure), {"WAN1": None, "WAN2": None})
        self.assertEqual(self.record(failure), {
            "WAN1": IncidentTransition.OPENED, "WAN2": None
        })
        self.record(failure, WanStatus.LINK_DOWN)
        self.assertEqual(self.record(failure, WanStatus.LINK_DOWN), {
            "WAN1": None, "WAN2": IncidentTransition.OPENED
        })
        self.record(WanStatus.ONLINE, WanStatus.LINK_DOWN)
        self.assertEqual(self.record(WanStatus.ONLINE, WanStatus.LINK_DOWN), {
            "WAN1": IncidentTransition.RECOVERED, "WAN2": None
        })
        self.assertEqual(self.query("""
            SELECT scope, opening_status, recovered_at IS NOT NULL
            FROM connectivity_incidents ORDER BY id
        """), [
            ("WAN1", "PARAMETERS_FAILURE", 1),
            ("WAN2", "LINK_DOWN", 0)
        ])
        self.assertEqual(self.query("SELECT COUNT(*) FROM notification_outbox"), [(3,)])

    def test_wan_and_general_incidents_are_independent(self):
        result = ConnectivityResult(True, False, False, False)
        self.database.save_connectivity_check(result, ConnectivityStatus.INTERNET_FAILURE)
        self.record(WanStatus.DNS_FAILURE)
        self.database.save_connectivity_check(result, ConnectivityStatus.INTERNET_FAILURE)
        self.record(WanStatus.DNS_FAILURE)
        self.assertEqual(self.query("""
            SELECT scope, opening_status FROM connectivity_incidents ORDER BY id
        """), [("GENERAL", "INTERNET_FAILURE"), ("WAN1", "DNS_FAILURE")])
        self.record(WanStatus.ONLINE)
        self.record(WanStatus.ONLINE)
        self.assertEqual(self.query("""
            SELECT scope, recovered_at IS NOT NULL FROM connectivity_incidents ORDER BY id
        """), [("GENERAL", 0), ("WAN1", 1)])

    def test_unknown_and_disabled_never_confirm_incident_or_recovery(self):
        failure = WanStatus.PARAMETERS_FAILURE
        uncertain = (WanStatus.UNKNOWN, WanStatus.PORT_DISABLED, WanStatus.DETECTION_DISABLED)
        for status in uncertain:
            with self.subTest(status=status):
                # Interrompe uma falha antes da confirmação.
                self.record(failure)
                self.record(status)
                self.assertIsNone(self.record(failure)["WAN1"])
                self.record(WanStatus.ONLINE)
        self.record(failure)
        self.record(failure)
        for status in uncertain:
            with self.subTest(recovery_status=status):
                self.record(WanStatus.ONLINE)
                self.record(status)
                self.assertIsNone(self.record(WanStatus.ONLINE)["WAN1"])
                self.record(failure)
        self.assertEqual(self.query("""
            SELECT scope, recovered_at IS NULL FROM connectivity_incidents
        """), [("WAN1", 1)])

    def test_query_failure_resets_confirmation_and_is_recorded(self):
        self.record(WanStatus.LINK_DOWN)
        self.database.save_wan_query_failure()
        self.assertEqual(self.query("""
            SELECT interface, status, raw_status, query_error
            FROM wan_checks WHERE query_error IS NOT NULL ORDER BY id
        """), [
            ("WAN1", "UNKNOWN", None, "WAN_QUERY_FAILED"),
            ("WAN2", "UNKNOWN", None, "WAN_QUERY_FAILED")
        ])
        self.assertIsNone(self.record(WanStatus.LINK_DOWN)["WAN1"])
        self.assertEqual(self.record(WanStatus.LINK_DOWN)["WAN1"], IncidentTransition.OPENED)
        self.record(WanStatus.ONLINE)
        self.database.save_wan_query_failure()
        self.assertIsNone(self.record(WanStatus.ONLINE)["WAN1"])
        self.assertEqual(self.record(WanStatus.ONLINE)["WAN1"], IncidentTransition.RECOVERED)

    def test_wan_state_survives_restart(self):
        self.record(WanStatus.LINK_DOWN)
        self.database = Database(self.db_path)
        self.assertEqual(self.record(WanStatus.LINK_DOWN)["WAN1"], IncidentTransition.OPENED)
        self.database = Database(self.db_path)
        self.assertIsNone(self.record(WanStatus.LINK_DOWN)["WAN1"])
        self.record(WanStatus.ONLINE)
        self.database = Database(self.db_path)
        self.assertEqual(self.record(WanStatus.ONLINE)["WAN1"], IncidentTransition.RECOVERED)
        self.assertEqual(self.query("SELECT COUNT(*) FROM connectivity_incidents"), [(1,)])

    def test_rolls_back_both_wans_if_notification_insert_fails(self):
        self.record(WanStatus.LINK_DOWN, WanStatus.LINK_DOWN)
        with closing(sqlite3.connect(self.db_path)) as connection, connection:
            connection.execute("""
                CREATE TRIGGER reject_wan2_notification
                BEFORE INSERT ON notification_outbox
                WHEN (SELECT scope FROM connectivity_incidents WHERE id = NEW.incident_id) = 'WAN2'
                BEGIN
                    SELECT RAISE(ABORT, 'Simulated WAN2 notification error');
                END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.record(WanStatus.LINK_DOWN, WanStatus.LINK_DOWN)
        self.assertEqual(self.query("SELECT COUNT(*) FROM wan_checks"), [(2,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM connectivity_incidents"), [(0,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM notification_outbox"), [(0,)])
        self.assertEqual(self.query("""
            SELECT interface, active_incident_id, failure_count, healthy_count
            FROM wan_incident_state ORDER BY interface
        """), [("WAN1", None, 1, 0), ("WAN2", None, 1, 0)])

    def test_rejects_partial_snapshot_before_writing(self):
        observations = self.observations(WanStatus.ONLINE)
        del observations["WAN2"]
        with self.assertRaises(ValueError):
            self.database.save_wan_checks(observations)
        self.assertEqual(self.query("SELECT COUNT(*) FROM wan_checks"), [(0,)])

    def test_existing_notification_worker_sends_wan_messages_in_order(self):
        self.database.set_wan_provider("WAN1", "Vivo")
        cases = [
            (WanStatus.LINK_DOWN, "2025-01-01T00:00:00+00:00"),
            (WanStatus.LINK_DOWN, "2025-01-01T00:00:10+00:00"),
            (WanStatus.ONLINE, "2025-01-01T00:00:20+00:00"),
            (WanStatus.ONLINE, "2025-01-01T00:00:30+00:00")
        ]
        for status, checked_at in cases:
            self.database.save_wan_checks(self.observations(status), checked_at)
        notifier = Mock()
        worker = NotificationWorker(self.database, notifier)
        self.assertTrue(worker.run_once())
        self.assertTrue(worker.run_once())
        self.assertFalse(worker.run_once())
        first_subject, first_body = notifier.send.call_args_list[0].args
        second_subject, second_body = notifier.send.call_args_list[1].args
        self.assertIn("Falha na WAN1 (Vivo)", first_subject)
        self.assertIn("LINK_DOWN", first_body)
        self.assertIn("já foi recuperado", first_body)
        self.assertIn("WAN1 (Vivo) restabelecida", second_subject)
        self.assertIn("Duração: 20.00 segundos", second_body)
        self.assertEqual(self.query("""
            SELECT transition, sent_at IS NOT NULL FROM notification_outbox ORDER BY id
        """), [("OPENED", 1), ("RECOVERED", 1)])

    def test_migrates_existing_database_without_discarding_incidents(self):
        old_path = self.db_path.with_name("old.db")
        # Esquema anterior à inclusão de scope, com incidente aberto e notificação pendente.
        with closing(sqlite3.connect(old_path)) as connection, connection:
            connection.executescript("""
                CREATE TABLE connectivity_incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    opened_at TEXT NOT NULL,
                    opening_status TEXT NOT NULL,
                    recovered_at TEXT
                );
                CREATE TABLE connectivity_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    active_incident_id INTEGER,
                    failure_count INTEGER NOT NULL DEFAULT 0,
                    healthy_count INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (active_incident_id) REFERENCES connectivity_incidents(id)
                );
                CREATE TABLE notification_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id INTEGER NOT NULL,
                    transition TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    sent_at TEXT,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    next_attempt_at TEXT NOT NULL,
                    last_error TEXT,
                    UNIQUE (incident_id, transition),
                    FOREIGN KEY (incident_id) REFERENCES connectivity_incidents(id)
                );
                INSERT INTO connectivity_incidents(id, opened_at, opening_status)
                VALUES (7, '2025-01-01T00:00:00+00:00', 'INTERNET_FAILURE');
                INSERT INTO connectivity_state(id, active_incident_id) VALUES (1, 7);
                INSERT INTO notification_outbox(
                    incident_id, transition, created_at, next_attempt_at, attempt_count
                ) VALUES (7, 'OPENED', '2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00', 2);
            """)
        database = Database(old_path)
        database = Database(old_path)  # A migração deve ser repetível.
        notification = database.get_next_notification("2025-01-02T00:00:00+00:00")
        self.assertEqual(notification.incident_id, 7)
        self.assertEqual(notification.scope, "GENERAL")
        self.assertEqual(notification.attempt_count, 2)
        result = ConnectivityResult(True, True, True, True)
        self.assertIsNone(database.save_connectivity_check(result, ConnectivityStatus.HEALTHY))
        self.assertEqual(database.save_connectivity_check(result, ConnectivityStatus.HEALTHY),
                         IncidentTransition.RECOVERED)
        with closing(sqlite3.connect(old_path)) as connection:
            self.assertEqual(connection.execute("""
                SELECT id, scope, recovered_at IS NOT NULL FROM connectivity_incidents
            """).fetchall(), [(7, "GENERAL", 1)])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM notification_outbox").fetchone()[0], 2)


if __name__ == "__main__":
    unittest.main()
