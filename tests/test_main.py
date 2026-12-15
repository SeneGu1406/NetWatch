import unittest

from unittest.mock import Mock, patch, call
from main import run_components
from app.receiver import SyslogReceiver
from app.continuous_monitor import ContinuousMonitor


class TestRunComponents(unittest.TestCase):

    def test_normal_execution(self):
        # Arrange
        receiver = Mock(spec=SyslogReceiver)

        continuous = Mock(spec=ContinuousMonitor)

        interval = 10

        manager = Mock()

        # Act
        with patch("main.threading.Event") as mock_event:
            with patch("main.threading.Thread") as mock_thread:

                stop_event = mock_event.return_value
                thread = mock_thread.return_value

                manager.attach_mock(thread, "thread")
                manager.attach_mock(receiver, "receiver")
                manager.attach_mock(stop_event, "stop_event")

                run_components(receiver, continuous, interval)

        # Assert
        mock_event.assert_called_once_with()
        mock_thread.assert_called_once_with(
            target=continuous.run,
            args=(stop_event, interval),
            name="ConnectivityMonitor"
        )
        thread.start.assert_called_once_with()
        receiver.start.assert_called_once_with()
        stop_event.set.assert_called_once_with()
        thread.join.assert_called_once_with()

        expected_calls = [
            call.thread.start(),
            call.receiver.start(),
            call.stop_event.set(),
            call.thread.join()
        ]
        self.assertEqual(manager.mock_calls, expected_calls)

    def test_shutdown_after_receiver_exception(self):

        # Arrange
        receiver = Mock(spec=SyslogReceiver)

        receiver.start.side_effect = RuntimeError(
            "Unexpected receiver error"
        )

        continuous = Mock(spec=ContinuousMonitor)

        interval = 10

        manager = Mock()

        # Act
        with patch("main.threading.Event") as mock_event:
            with patch("main.threading.Thread") as mock_thread:

                stop_event = mock_event.return_value
                thread = mock_thread.return_value

                manager.attach_mock(thread, "thread")
                manager.attach_mock(receiver, "receiver")
                manager.attach_mock(stop_event, "stop_event")

                with self.assertRaises(RuntimeError):
                    run_components(
                        receiver,
                        continuous,
                        interval
                    )

        # Assert
        mock_event.assert_called_once_with()

        mock_thread.assert_called_once_with(
            target=continuous.run,
            args=(stop_event, interval),
            name="ConnectivityMonitor"
        )

        thread.start.assert_called_once_with()
        receiver.start.assert_called_once_with()
        stop_event.set.assert_called_once_with()
        thread.join.assert_called_once_with()

        expected_calls = [
            call.thread.start(),
            call.receiver.start(),
            call.stop_event.set(),
            call.thread.join()
        ]

        self.assertEqual(manager.mock_calls, expected_calls)



if __name__ == "__main__":
    unittest.main()