import unittest

from unittest.mock import Mock, patch, call

from main import run_components, load_email_config

from app.receiver import SyslogReceiver
from app.continuous_monitor import ContinuousMonitor
from app.notification_worker import NotificationWorker


class TestRunComponents(unittest.TestCase):

    def setUp(self):

        self.receiver = Mock(spec=SyslogReceiver)

        self.continuous = Mock(spec=ContinuousMonitor)

        self.worker = Mock(spec=NotificationWorker)

        self.stop_event = Mock()

        self.monitor_thread = Mock()

        self.notification_thread = Mock()

        self.manager = Mock()

        self.manager.attach_mock(
            self.receiver,
            "receiver"
        )

        self.manager.attach_mock(
            self.stop_event,
            "stop_event"
        )

        self.manager.attach_mock(
            self.monitor_thread,
            "monitor_thread"
        )

        self.manager.attach_mock(
            self.notification_thread,
            "notification_thread"
        )

        event_patch = patch(
            "main.threading.Event",
            return_value=self.stop_event
        )

        self.mock_event = event_patch.start()

        self.addCleanup(event_patch.stop)

        thread_patch = patch(
            "main.threading.Thread",
            side_effect=[
                self.monitor_thread,
                self.notification_thread
            ]
        )

        self.mock_thread = thread_patch.start()

        self.addCleanup(thread_patch.stop)

    def execute_components(self):

        run_components(
            self.receiver,
            self.continuous,
            self.worker,
            interval=10,
            notification_interval=5
        )

    def test_normal_execution(self):

        self.execute_components()

        self.mock_event.assert_called_once_with()

        self.assertEqual(
            self.mock_thread.call_args_list,
            [
                call(
                    target=self.continuous.run,
                    args=(self.stop_event, 10),
                    name="ConnectivityMonitor"
                ),
                call(
                    target=self.worker.run,
                    args=(self.stop_event, 5),
                    name="NotificationWorker"
                )
            ]
        )

        expected_calls = [
            call.monitor_thread.start(),
            call.notification_thread.start(),
            call.receiver.start(),
            call.stop_event.set(),
            call.monitor_thread.join(),
            call.notification_thread.join()
        ]

        self.assertEqual(
            self.manager.mock_calls,
            expected_calls
        )

    def test_shutdown_after_receiver_exception(self):

        self.receiver.start.side_effect = RuntimeError(
            "Unexpected receiver error"
        )

        with self.assertRaises(RuntimeError):

            self.execute_components()

        expected_calls = [
            call.monitor_thread.start(),
            call.notification_thread.start(),
            call.receiver.start(),
            call.stop_event.set(),
            call.monitor_thread.join(),
            call.notification_thread.join()
        ]

        self.assertEqual(
            self.manager.mock_calls,
            expected_calls
        )

    def test_shutdown_after_thread_start_failure(self):

        self.notification_thread.start.side_effect = (
            RuntimeError("Unable to start thread")
        )

        with self.assertRaises(RuntimeError):

            self.execute_components()

        expected_calls = [
            call.monitor_thread.start(),
            call.notification_thread.start(),
            call.stop_event.set(),
            call.monitor_thread.join()
        ]

        self.assertEqual(
            self.manager.mock_calls,
            expected_calls
        )

        self.receiver.start.assert_not_called()

        self.notification_thread.join.assert_not_called()

class TestEmailConfiguration(unittest.TestCase):

    def test_load_email_config(self):

        variables = {
            "NETWATCH_SMTP_HOST": "smtp.example.com",
            "NETWATCH_SMTP_USERNAME": "sender@example.com",
            "NETWATCH_SMTP_PASSWORD": "test-password",
            "NETWATCH_SMTP_RECIPIENT": "recipient@example.com"
        }

        with patch.dict(
            "main.os.environ",
            variables,
            clear=True
        ):

            config = load_email_config()

        self.assertEqual(
            config.host,
            "smtp.example.com"
        )

        self.assertEqual(config.port, 465)

        self.assertEqual(
            config.username,
            "sender@example.com"
        )

        self.assertEqual(
            config.password,
            "test-password"
        )

        self.assertEqual(
            config.recipient,
            "recipient@example.com"
        )

        self.assertEqual(config.security, "ssl")

    def test_missing_email_configuration(self):

        with patch.dict(
            "main.os.environ",
            {},
            clear=True
        ):

            with self.assertRaises(ValueError):

                load_email_config()

    def test_empty_password_is_rejected(self):

        variables = {
            "NETWATCH_SMTP_HOST": "smtp.example.com",
            "NETWATCH_SMTP_USERNAME": "sender@example.com",
            "NETWATCH_SMTP_PASSWORD": "",
            "NETWATCH_SMTP_RECIPIENT": "recipient@example.com"
        }

        with patch.dict(
            "main.os.environ",
            variables,
            clear=True
        ):

            with self.assertRaisesRegex(
                ValueError,
                "NETWATCH_SMTP_PASSWORD"
            ):

                load_email_config()

if __name__ == "__main__":
    unittest.main()