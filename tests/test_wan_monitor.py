import unittest

from unittest.mock import Mock, call, ANY

from selenium.common.exceptions import (
    TimeoutException,
    WebDriverException
)

from app.wan_monitor import (
    WanMonitor,
    WanMonitorError
)

from app.wan_parser import (
    WanObservation,
    WanStatus,
    WanParseError
)

class TestWanMonitor(unittest.TestCase):

    def setUp(self):

        self.driver = Mock()

        self.driver_factory = Mock(
            return_value=self.driver
        )

        self.monitor = WanMonitor(
            base_url="http://192.168.0.1",
            username="test_user",
            password="test_password",
            driver_factory=self.driver_factory
        )

        self.observations = {
            "WAN1": WanObservation(
                interface="WAN1",
                status=WanStatus.PARAMETERS_FAILURE,
                raw_status="wanconn_fail_dial"
            ),
            "WAN2": WanObservation(
                interface="WAN2",
                status=WanStatus.ONLINE,
                raw_status="wanconn_ok"
            )
        }

        self.monitor._login = Mock()

        self.monitor._read_observations = Mock(
            return_value=self.observations
        )

        self.monitor._logout = Mock()

    def test_successful_check(self):

        # Arrange
        manager = Mock()

        manager.attach_mock(
            self.monitor._login,
            "login"
        )

        manager.attach_mock(
            self.monitor._read_observations,
            "read"
        )

        manager.attach_mock(
            self.monitor._logout,
            "logout"
        )

        manager.attach_mock(
            self.driver.quit,
            "quit"
        )

        # Act
        result = self.monitor.check()

        # Assert
        self.assertEqual(
            result,
            self.observations
        )

        self.driver_factory.assert_called_once_with()

        expected_calls = [
            call.login(self.driver, ANY),
            call.read(self.driver, ANY),
            call.logout(self.driver, ANY),
            call.quit()
        ]

        self.assertEqual(
            manager.mock_calls,
            expected_calls
        )

    def test_cleanup_after_read_failure(self):

        # Arrange
        self.monitor._read_observations.side_effect = (
            WanParseError("Invalid HTML")
        )

        # Act
        with self.assertRaises(WanMonitorError):
            self.monitor.check()

        # Assert
        self.monitor._logout.assert_called_once()

        self.driver.quit.assert_called_once_with()

    def test_login_failure(self):

        # Arrange
        self.monitor._login.side_effect = (
            TimeoutException("Login timeout")
        )

        # Act
        with self.assertRaises(WanMonitorError):
            self.monitor.check()

        # Assert
        self.monitor._read_observations.assert_not_called()

        self.monitor._logout.assert_not_called()

        self.driver.quit.assert_called_once_with()

    def test_logout_failure(self):

        # Arrange
        self.monitor._logout.side_effect = (
            TimeoutException("Logout timeout")
        )

        # Act
        with self.assertLogs(
            "app.wan_monitor",
            level="ERROR"
        ) as logs:

            with self.assertRaises(WanMonitorError):
                self.monitor.check()

        # Assert
        self.driver.quit.assert_called_once_with()

        self.assertIn(
            "Falha ao encerrar a sessão do roteador.",
            logs.output[0]
        )

    def test_browser_quit_failure(self):

        # Arrange
        self.driver.quit.side_effect = (
            WebDriverException("Browser error")
        )

        # Act
        with self.assertLogs(
            "app.wan_monitor",
            level="ERROR"
        ) as logs:

            with self.assertRaises(WanMonitorError):
                self.monitor.check()

        # Assert
        self.monitor._logout.assert_called_once()

        self.assertIn(
            "Falha ao encerrar o navegador.",
            logs.output[0]
        )

    def test_browser_creation_failure(self):

        # Arrange
        self.driver_factory.side_effect = (
            WebDriverException("Unable to start browser")
        )

        # Act
        with self.assertRaises(WanMonitorError):
            self.monitor.check()

        # Assert
        self.monitor._login.assert_not_called()

        self.monitor._logout.assert_not_called()

        self.driver.quit.assert_not_called()

if __name__ == "__main__":
    unittest.main()