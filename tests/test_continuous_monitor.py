import unittest
import threading

from unittest.mock import Mock
from app.connectivity import (
    ConnectivityMonitor,
    ConnectivityResult
)
from app.classifier import ConnectivityStatus
from app.continuous_monitor import ContinuousMonitor


class TestContinuousMonitor(unittest.TestCase):


    def test_run_once_healthy(self):

        # Arrange
        monitor = Mock(spec=ConnectivityMonitor)

        monitor.check.return_value = ConnectivityResult(
            gateway=True,
            internet_ping=True,
            dns=True,
            https=True
        )

        continuous = ContinuousMonitor(monitor)

        # Act
        status = continuous.run_once()

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.HEALTHY
        )

        monitor.check.assert_called_once()


    def test_run_once_internet_failure(self):

        # Arrange
        monitor = Mock(spec=ConnectivityMonitor)

        monitor.check.return_value = ConnectivityResult(
            gateway=True,
            internet_ping=False,
            dns=False,
            https=False
        )

        continuous = ContinuousMonitor(monitor)

        # Act
        status = continuous.run_once()

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.INTERNET_FAILURE
        )

        monitor.check.assert_called_once()


    def test_run_once_degraded(self):

        # Arrange
        monitor = Mock(spec=ConnectivityMonitor)

        monitor.check.return_value = ConnectivityResult(
            gateway=True,
            internet_ping=False,
            dns=True,
            https=True
        )

        continuous = ContinuousMonitor(monitor)

        # Act
        status = continuous.run_once()

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.DEGRADED
        )

        monitor.check.assert_called_once()


    def test_run_once_unknown(self):

        # Arrange
        monitor = Mock(spec=ConnectivityMonitor)

        monitor.check.return_value = ConnectivityResult(
            gateway=None,
            internet_ping=None,
            dns=False,
            https=False
        )

        continuous = ContinuousMonitor(monitor)

        # Act
        status = continuous.run_once()

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.UNKNOWN
        )

        monitor.check.assert_called_once()


    def test_run_once_logs_status(self):

        # Arrange
        monitor = Mock(spec=ConnectivityMonitor)

        monitor.check.return_value = ConnectivityResult(
            gateway=True,
            internet_ping=True,
            dns=True,
            https=True
        )

        continuous = ContinuousMonitor(monitor)

        # Act
        with self.assertLogs(
            "app.continuous_monitor",
            level="INFO"
        ) as logs:

            continuous.run_once()

        # Assert
        self.assertIn(
            "Connectivity status: HEALTHY",
            logs.output[0]
        )


    def test_run_stops_after_one_cycle(self):

        # Arrange
        monitor = Mock(spec=ConnectivityMonitor)

        monitor.check.return_value = ConnectivityResult(
            gateway=True,
            internet_ping=True,
            dns=True,
            https=True
        )

        continuous = ContinuousMonitor(monitor)

        stop_event = Mock(spec=threading.Event)

        stop_event.is_set.side_effect = [False, True]
        stop_event.wait.return_value = True

        # Act
        continuous.run(stop_event, 60)

        # Assert
        monitor.check.assert_called_once()

        stop_event.wait.assert_called_once_with(60)


    def test_run_multiple_cycles(self):

        # Arrange
        monitor = Mock(spec=ConnectivityMonitor)

        monitor.check.side_effect = [
            ConnectivityResult(
                gateway=True,
                internet_ping=True,
                dns=True,
                https=True
            ),
            ConnectivityResult(
                gateway=True,
                internet_ping=False,
                dns=False,
                https=False
            ),
            ConnectivityResult(
                gateway=True,
                internet_ping=True,
                dns=True,
                https=True
            )
        ]

        continuous = ContinuousMonitor(monitor)

        stop_event = Mock(spec=threading.Event)

        stop_event.is_set.side_effect = [False, False, False]
        stop_event.wait.side_effect = [False, False, True]

        # Act
        with self.assertLogs(
            "app.continuous_monitor",
            level="INFO"
        ) as logs:

            continuous.run(stop_event, 60)

        # Assert
        self.assertEqual(monitor.check.call_count, 3)
        self.assertEqual(stop_event.wait.call_count, 3)

        self.assertEqual(len(logs.output), 3)

        self.assertIn(
            "Connectivity status: HEALTHY",
            logs.output[0]
        )

        self.assertIn(
            "Connectivity status: INTERNET_FAILURE",
            logs.output[1]
        )

        self.assertIn(
            "Connectivity status: HEALTHY",
            logs.output[2]
        )


    def test_run_continues_after_exception(self):

        # Arrange
        monitor = Mock(spec=ConnectivityMonitor)

        monitor.check.side_effect = [
            RuntimeError("Unexpected monitoring error"),
            ConnectivityResult(
                gateway=True,
                internet_ping=True,
                dns=True,
                https=True
            )
        ]

        continuous = ContinuousMonitor(monitor)

        stop_event = Mock(spec=threading.Event)

        stop_event.is_set.side_effect = [False, False]
        stop_event.wait.side_effect = [False, True]

        # Act
        with self.assertLogs(
            "app.continuous_monitor",
            level="INFO"
        ) as logs:

            continuous.run(stop_event, 60)

        # Assert
        self.assertEqual(monitor.check.call_count, 2)
        self.assertEqual(stop_event.wait.call_count, 2)

        self.assertEqual(len(logs.output), 2)

        self.assertIn(
            "Connectivity monitoring cycle failed",
            logs.output[0]
        )

        self.assertIn(
            "Connectivity status: HEALTHY",
            logs.output[1]
        )


    def test_run_stops_before_first_cycle(self):

        # Arrange
        monitor = Mock(spec=ConnectivityMonitor)

        continuous = ContinuousMonitor(monitor)

        stop_event = threading.Event()
        stop_event.set()

        # Act
        continuous.run(stop_event, 60)

        # Assert
        monitor.check.assert_not_called()

if __name__ == "__main__":
    unittest.main()