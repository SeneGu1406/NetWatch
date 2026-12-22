import unittest

from unittest.mock import Mock, patch

from selenium.common.exceptions import TimeoutException

from app.wan_monitor import WanMonitor, WanSessionUncertainError
from app.wan_parser import WanStatus


BASE_URL = "http://192.168.0.1"
INDEX = BASE_URL + "/userRpm/Index.htm"
DIAGNOSTIC = BASE_URL + "/userRpm/DiagnosticOnline.htm?refresh"

DIAGNOSTIC_HTML = """
<script>
var diaOnlinePara = new Array(2, 9);
var diaOnlineListPara = new Array(
    "WAN1", "enablemanual", "", "", "wanconn_fail_dial", "", "", "", "",
    "WAN2", "enablemanual", "", "", "wanconn_ok", "", "", "", "",
    0, 0
);
</script>
"""


class TestWanFrameRecovery(unittest.TestCase):

    def setUp(self):
        self.driver = Mock()
        self.driver.current_url = BASE_URL + "/"
        self.driver.page_source = DIAGNOSTIC_HTML
        self.driver.execute_script.return_value = {
            "ready": True,
            "frames": 0,
            "loginField": False,
            "logonInfo": False,
            "emptyBody": True
        }
        self.driver.get.side_effect = self.navigate
        self.user = Mock()
        self.password = Mock()
        self.button = Mock()
        self.button.click.side_effect = self.after_login
        self.wait = Mock()
        self.wait.until.side_effect = [
            self.user, self.password, self.button,
            TimeoutException("missing frame")
        ]
        self.monitor = WanMonitor(
            BASE_URL, "test-user", "test-password",
            driver_factory=Mock(return_value=self.driver)
        )

    def navigate(self, url):
        self.driver.current_url = url

    def after_login(self):
        self.driver.current_url = INDEX

    def permit_direct_read(self):
        steps = iter([
            self.user, self.password, self.button,
            TimeoutException("missing frame")
        ])
        def run_condition(condition):
            try:
                step = next(steps)
            except StopIteration:
                result = condition(self.driver)
                if not result:
                    raise TimeoutException("diagnostics not validated")
                return result
            if isinstance(step, Exception):
                raise step
            return step
        self.wait.until.side_effect = run_condition

    def test_blank_index_recovers_without_second_login(self):
        self.permit_direct_read()
        with patch("app.wan_monitor.WebDriverWait", return_value=self.wait), patch.object(
            self.monitor, "_logout"
        ) as logout, patch.object(self.monitor, "_read_observations") as read:
            observations = self.monitor.check()
        self.assertEqual(observations["WAN1"].status, WanStatus.PARAMETERS_FAILURE)
        self.assertEqual(observations["WAN2"].status, WanStatus.ONLINE)
        self.button.click.assert_called_once_with()
        self.assertEqual(
            [call.args[0] for call in self.driver.get.call_args_list],
            [BASE_URL + "/", DIAGNOSTIC]
        )
        read.assert_not_called()
        logout.assert_called_once_with(self.driver, self.wait)
        self.driver.quit.assert_called_once_with()

    def test_login_screen_does_not_trigger_fallback(self):
        self.driver.execute_script.return_value["loginField"] = True
        with self.assertRaises(WanSessionUncertainError):
            self.monitor._login(self.driver, self.wait)
        self.driver.get.assert_called_once_with(BASE_URL + "/")
        self.button.click.assert_called_once_with()

    def test_fallback_rejects_other_origin(self):
        self.button.click.side_effect = lambda: self.navigate(
            "http://example.invalid/userRpm/Index.htm"
        )
        with self.assertRaises(WanSessionUncertainError):
            self.monitor._login(self.driver, self.wait)
        self.driver.get.assert_called_once_with(BASE_URL + "/")

    def test_fallback_rejects_nonempty_or_unfinished_page(self):
        for field, value in (
            ("emptyBody", False), ("ready", False), ("frames", 1),
            ("logonInfo", True)
        ):
            with self.subTest(field=field):
                self.setUp()
                self.driver.execute_script.return_value[field] = value
                with self.assertRaises(WanSessionUncertainError):
                    self.monitor._login(self.driver, self.wait)
                self.driver.get.assert_called_once_with(BASE_URL + "/")

    def test_direct_read_failure_pauses_even_if_browser_closes(self):
        self.wait.until.side_effect = [
            self.user, self.password, self.button,
            TimeoutException("missing frame"), TimeoutException("no diagnostics")
        ]
        with patch("app.wan_monitor.WebDriverWait", return_value=self.wait), patch.object(
            self.monitor, "_logout"
        ) as logout:
            with self.assertRaises(WanSessionUncertainError):
                self.monitor.check()
        self.button.click.assert_called_once_with()
        logout.assert_not_called()
        self.driver.quit.assert_called_once_with()

    def test_direct_read_redirect_to_login_cannot_confirm_session(self):
        self.permit_direct_read()

        def redirect(url):
            self.navigate(BASE_URL + "/logon/logon.htm" if url == DIAGNOSTIC else url)

        self.driver.get.side_effect = redirect
        with self.assertRaises(WanSessionUncertainError):
            self.monitor._login(self.driver, self.wait)
        self.button.click.assert_called_once_with()

    def test_invalid_direct_snapshot_does_not_confirm_login(self):
        self.wait.until.side_effect = [
            self.user, self.password, self.button,
            TimeoutException("missing frame"),
            '<script>var diaOnlinePara = new Array(2, 9);</script>'
        ]
        with self.assertRaises(WanSessionUncertainError):
            self.monitor._login(self.driver, self.wait)
        self.button.click.assert_called_once_with()

    def test_normal_frame_flow_does_not_query_direct_url(self):
        self.wait.until.side_effect = [self.user, self.password, self.button, True]
        self.assertIsNone(self.monitor._login(self.driver, self.wait))
        self.driver.get.assert_called_once_with(BASE_URL + "/")
        self.button.click.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
