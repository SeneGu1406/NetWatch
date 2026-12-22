import unittest

from contextlib import ExitStack
from tempfile import TemporaryDirectory
from pathlib import Path

from unittest.mock import Mock, patch, call

from main import (
    main, run_components,
    load_router_credentials,
    validate_wan_settings
)
from app.wan_monitor import (
    WanMonitor, WanMonitorError, WanSessionUncertainError,
    create_chrome_driver
)
from app.wan_parser import WanParseError
from selenium.common.exceptions import WebDriverException


class TestWanIntegration(unittest.TestCase):

    def setUp(self):
        self.receiver = Mock()
        self.continuous = Mock()
        self.worker = Mock()
        self.wan = Mock()
        self.event = Mock()
        self.threads = [Mock(), Mock(), Mock()]
        self.manager = Mock()
        for name, obj in [
            ("receiver", self.receiver), ("stop_event", self.event),
            ("general", self.threads[0]), ("notification", self.threads[1]),
            ("wan", self.threads[2])
        ]:
            self.manager.attach_mock(obj, name)

    def execute(self):
        with patch("main.threading.Event", return_value=self.event), patch(
            "main.threading.Thread", side_effect=self.threads
        ) as thread_factory:
            try:
                run_components(
                    self.receiver, self.continuous, self.worker,
                    interval=10, notification_interval=5,
                    wan_continuous=self.wan, wan_interval=120
                )
            finally:
                thread_factory.assert_any_call(
                    target=self.wan.run, args=(self.event, 120),
                    name="WanMonitor"
                )

    def test_three_threads_share_stop_event(self):
        self.execute()
        self.assertEqual(self.manager.mock_calls, [
            call.general.start(),
            call.notification.start(),
            call.wan.start(),
            call.receiver.start(),
            call.stop_event.set(),
            call.general.join(),
            call.notification.join(),
            call.wan.join()
        ])

    def test_wan_start_error_joins_started_threads(self):
        self.threads[2].start.side_effect = RuntimeError("test")
        with self.assertRaises(RuntimeError):
            self.execute()
        self.assertEqual(self.manager.mock_calls, [
            call.general.start(), call.notification.start(), call.wan.start(),
            call.stop_event.set(), call.general.join(), call.notification.join()
        ])

    def test_router_credentials_are_loaded_from_environment(self):
        with patch.dict("main.os.environ", {
            "NETWATCH_ROUTER_USERNAME": "test-user",
            "NETWATCH_ROUTER_PASSWORD": "test-password"
        }, clear=True):
            self.assertEqual(
                load_router_credentials(), ("test-user", "test-password")
            )

    def test_missing_router_password_is_rejected(self):
        with patch.dict("main.os.environ", {
            "NETWATCH_ROUTER_USERNAME": "test-user"
        }, clear=True):
            with self.assertRaisesRegex(ValueError, "NETWATCH_ROUTER_PASSWORD"):
                load_router_credentials()

    def test_valid_private_router(self):
        validate_wan_settings("192.168.0.1", 60)

    def test_rejects_invalid_router_address(self):
        for address in ("127.0.0.1", "8.8.8.8", "not-an-ip"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                validate_wan_settings(address, 120)

    def test_rejects_unsafe_poll_intervals(self):
        for interval in (0, 30, float("nan"), float("inf")):
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                validate_wan_settings("192.168.0.1", interval)

    def test_main_wires_wan_monitor_when_enabled(self):
        with TemporaryDirectory() as directory, ExitStack() as stack:
            path = Path(directory)
            stack.enter_context(patch.dict("main.os.environ", {
                "NETWATCH_SMTP_HOST": "smtp.example.com",
                "NETWATCH_SMTP_USERNAME": "sender@example.com",
                "NETWATCH_SMTP_PASSWORD": "test-smtp",
                "NETWATCH_SMTP_RECIPIENT": "receiver@example.com",
                "NETWATCH_ROUTER_USERNAME": "test-user",
                "NETWATCH_ROUTER_PASSWORD": "test-router"
            }, clear=True))
            stack.enter_context(patch("sys.argv", [
                "main.py", "--enable-wan-monitor", "--router", "192.168.0.1",
                "--db-path", str(path / "test.db"), "--log-dir", str(path / "logs"),
                "--wan-interval", "60", "--wan1-provider", "Vivo",
                "--wan2-provider", "Desktop"
            ]))
            database = stack.enter_context(patch("main.Database"))
            for name in ("SyslogReceiver", "ConnectivityMonitor",
                         "ContinuousMonitor", "EmailNotifier", "NotificationWorker",
                         "logging.basicConfig", "RotatingFileHandler"):
                stack.enter_context(patch("main." + name))
            runner = stack.enter_context(patch("main.run_components"))
            wan_monitor = stack.enter_context(patch("app.wan_monitor.WanMonitor"))
            chrome = stack.enter_context(patch("app.wan_monitor.create_chrome_driver"))
            continuous_wan = stack.enter_context(
                patch("app.wan_continuous_monitor.WanContinuousMonitor")
            )
            main()
            self.assertEqual(database.return_value.set_wan_provider.call_args_list, [
                call("WAN1", "Vivo"), call("WAN2", "Desktop")
            ])
            self.assertEqual(wan_monitor.call_args.kwargs["base_url"], "http://192.168.0.1")
            self.assertEqual(wan_monitor.call_args.kwargs["username"], "test-user")
            self.assertEqual(wan_monitor.call_args.kwargs["password"], "test-router")
            wan_monitor.call_args.kwargs["driver_factory"]()
            chrome.assert_called_once_with(headless=True)
            continuous_wan.assert_called_once_with(
                wan_monitor.return_value, database.return_value
            )
            self.assertIs(
                runner.call_args.kwargs["wan_continuous"], continuous_wan.return_value
            )
            self.assertEqual(runner.call_args.kwargs["wan_interval"], 60)

    def test_main_rejects_missing_credentials_before_initialization(self):
        with patch("sys.argv", ["main.py", "--enable-wan-monitor",
                                "--router", "192.168.0.1"]), patch.dict(
            "main.os.environ", {
                "NETWATCH_SMTP_HOST": "smtp.example.com",
                "NETWATCH_SMTP_USERNAME": "sender@example.com",
                "NETWATCH_SMTP_PASSWORD": "test-smtp",
                "NETWATCH_SMTP_RECIPIENT": "receiver@example.com"
            }, clear=True
        ), patch("main.Database") as database, patch("sys.stderr"):
            with self.assertRaises(SystemExit) as raised:
                main()
        self.assertEqual(raised.exception.code, 2)
        database.assert_not_called()

    def test_headless_browser_options(self):
        with patch("app.wan_monitor.webdriver.ChromeOptions") as options, patch(
            "app.wan_monitor.webdriver.Chrome"
        ) as chrome:
            create_chrome_driver()
            options.return_value.add_argument.assert_called_once_with("--headless")
            chrome.assert_called_once_with(options=options.return_value)


class TestWanSessionSafety(unittest.TestCase):

    def setUp(self):
        self.driver = Mock()
        self.monitor = WanMonitor(
            "http://192.168.0.1", "test-user", "test-password",
            driver_factory=Mock(return_value=self.driver)
        )
        self.monitor._login = Mock()
        self.monitor._read_observations = Mock()
        self.monitor._logout = Mock()

    def test_read_failure_with_successful_logout_may_retry(self):
        self.monitor._read_observations.side_effect = WanParseError("test")
        with self.assertRaises(WanMonitorError) as raised:
            self.monitor.check()
        self.assertNotIsInstance(raised.exception, WanSessionUncertainError)
        self.monitor._logout.assert_called_once()
        self.driver.quit.assert_called_once_with()

    def test_read_and_logout_failure_is_uncertain(self):
        self.monitor._read_observations.side_effect = WanParseError("test")
        self.monitor._logout.side_effect = WebDriverException("test")
        with self.assertLogs("app.wan_monitor", level="ERROR"):
            with self.assertRaises(WanSessionUncertainError):
                self.monitor.check()
        self.driver.quit.assert_called_once_with()

    def test_login_failure_is_uncertain(self):
        self.monitor._login.side_effect = WebDriverException("test")
        with self.assertRaises(WanSessionUncertainError):
            self.monitor.check()
        self.monitor._logout.assert_not_called()
        self.driver.quit.assert_called_once_with()

    def test_wrong_login_origin_does_not_send_credentials(self):
        monitor = WanMonitor(
            "http://192.168.0.1", "test-user", "test-password"
        )
        self.driver.current_url = "http://example.invalid/"
        wait = Mock()
        with self.assertRaises(WanSessionUncertainError):
            monitor._login(self.driver, wait)
        wait.until.return_value.send_keys.assert_not_called()


if __name__ == "__main__":
    unittest.main()
