import sqlite3
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from unittest.mock import Mock

from app.database import Database
from app.wan_monitor import (
    WanMonitor,
    WanMonitorError,
    WanSessionUncertainError
)
from app.wan_continuous_monitor import WanContinuousMonitor
from app.wan_parser import WanObservation, WanStatus


class TestWanContinuousMonitor(unittest.TestCase):

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.db"
        self.database = Database(self.path)
        self.monitor = Mock(spec=WanMonitor)
        self.monitor.check.return_value = {
            "WAN1": WanObservation(
                "WAN1", WanStatus.PARAMETERS_FAILURE, "wanconn_fail_dial"
            ),
            "WAN2": WanObservation("WAN2", WanStatus.ONLINE, "wanconn_ok")
        }
        self.continuous = WanContinuousMonitor(self.monitor, self.database)
        self.stop_event = Mock()
        self.stop_event.is_set.return_value = False
        self.stop_event.wait.return_value = True

    def query(self, sql):
        with closing(sqlite3.connect(self.path)) as connection:
            return connection.execute(sql).fetchall()

    def test_real_database_confirms_incident_after_two_checks(self):
        with self.assertLogs("app.wan_continuous_monitor", level="INFO") as logs:
            self.assertTrue(self.continuous.run_once())
            self.assertTrue(self.continuous.run_once())
        self.assertEqual(self.query(
            "SELECT scope, opening_status FROM connectivity_incidents"
        ), [("WAN1", "PARAMETERS_FAILURE")])
        self.assertEqual(self.query(
            "SELECT COUNT(*) FROM notification_outbox"
        ), [(1,)])
        self.assertIn("WAN incident: WAN1 | OPENED", "\n".join(logs.output))

    def test_query_error_is_not_a_wan_outage(self):
        self.continuous.run_once()
        self.monitor.check.side_effect = WanMonitorError("test")
        with self.assertLogs("app.wan_continuous_monitor", level="WARNING"):
            self.assertFalse(self.continuous.run_once())
        self.monitor.check.side_effect = None
        self.continuous.run_once()
        self.assertEqual(self.query(
            "SELECT interface, status FROM wan_checks "
            "WHERE query_error IS NOT NULL ORDER BY id"
        ), [("WAN1", "UNKNOWN"), ("WAN2", "UNKNOWN")])
        self.assertEqual(self.query(
            "SELECT COUNT(*) FROM connectivity_incidents"
        ), [(0,)])

    def test_waits_normal_interval(self):
        self.continuous.run(self.stop_event, 120)
        self.monitor.check.assert_called_once_with()
        self.stop_event.wait.assert_called_once_with(120)

    def test_stopped_before_first_check(self):
        self.stop_event.is_set.return_value = True
        self.continuous.run(self.stop_event, 120)
        self.monitor.check.assert_not_called()
        self.stop_event.wait.assert_not_called()

    def test_retries_query_failure_with_longer_delay(self):
        self.monitor.check.side_effect = [
            WanMonitorError("test"), self.monitor.check.return_value
        ]
        self.stop_event.wait.side_effect = [False, True]
        with self.assertLogs("app.wan_continuous_monitor", level="INFO"):
            self.continuous.run(self.stop_event, 120)
        self.assertEqual(self.monitor.check.call_count, 2)
        self.assertEqual(
            [call.args for call in self.stop_event.wait.call_args_list],
            [(300,), (120,)]
        )

    def test_unconfirmed_session_pauses_monitor_and_records_failure(self):
        self.monitor.check.side_effect = WanSessionUncertainError("test")
        with self.assertLogs("app.wan_continuous_monitor", level="CRITICAL"):
            self.continuous.run(self.stop_event, 120)
        self.monitor.check.assert_called_once_with()
        self.stop_event.wait.assert_not_called()
        self.assertEqual(self.query(
            "SELECT COUNT(*) FROM wan_checks WHERE query_error IS NOT NULL"
        ), [(2,)])

    def test_session_pause_even_if_database_fails(self):
        self.monitor.check.side_effect = WanSessionUncertainError("test")
        self.continuous.database = Mock(spec=Database)
        self.continuous.database.save_wan_query_failure.side_effect = (
            sqlite3.OperationalError("test")
        )
        with self.assertLogs("app.wan_continuous_monitor", level="ERROR"):
            self.continuous.run(self.stop_event, 120)
        self.monitor.check.assert_called_once_with()
        self.stop_event.wait.assert_not_called()

    def test_database_error_retries_with_longer_delay(self):
        self.continuous.database = Mock(spec=Database)
        self.continuous.database.save_wan_checks.side_effect = (
            sqlite3.OperationalError("test")
        )
        with self.assertLogs("app.wan_continuous_monitor", level="ERROR"):
            self.continuous.run(self.stop_event, 120)
        self.stop_event.wait.assert_called_once_with(300)
        self.continuous.database.save_wan_query_failure.assert_not_called()

    def test_unexpected_error_pauses_without_leaking_details(self):
        self.monitor.check.side_effect = RuntimeError("secret-test-value")
        with self.assertLogs("app.wan_continuous_monitor", level="CRITICAL") as logs:
            self.continuous.run(self.stop_event, 120)
        self.monitor.check.assert_called_once_with()
        self.stop_event.wait.assert_not_called()
        self.assertNotIn("secret-test-value", "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()
