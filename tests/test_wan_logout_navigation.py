import unittest

from unittest.mock import Mock

from selenium.common.exceptions import TimeoutException

from app.wan_monitor import WanMonitor, WanSessionUncertainError


BASE = "http://192.168.0.1"
INDEX = BASE + "/userRpm/Index.htm"
LOGOUT = BASE + "/logon/logout.htm"
LOGIN = BASE + "/logon/logon.htm"


class TestWanLogoutNavigation(unittest.TestCase):

    def setUp(self):
        self.driver = Mock()
        self.driver.current_url = INDEX
        self.wait = Mock()
        self.monitor = WanMonitor(BASE, "test-user", "test-password")
        self.user = Mock()
        self.password = Mock()
        self.user.is_displayed.return_value = True
        self.password.is_displayed.return_value = True
        self.driver.find_elements.side_effect = (
            lambda by, value: [self.user] if value == "txt_usr_name"
            else [self.password] if value == "txt_password" else []
        )

    def confirm_at(self, url):
        def until(condition):
            self.driver.current_url = url
            if not condition(self.driver):
                raise TimeoutException("login page did not appear")
            return True
        self.wait.until.side_effect = until

    def test_logout_navigates_from_authenticated_document(self):
        self.confirm_at(LOGIN)
        self.monitor._logout(self.driver, self.wait)
        self.driver.switch_to.default_content.assert_called_once_with()
        self.driver.execute_script.assert_called_once_with(
            "window.location.href = arguments[0];", LOGOUT
        )
        self.driver.get.assert_not_called()

    def test_logout_from_direct_diagnostic_page(self):
        self.driver.current_url = BASE + "/userRpm/DiagnosticOnline.htm?refresh"
        self.confirm_at(LOGIN)
        self.monitor._logout(self.driver, self.wait)
        self.driver.execute_script.assert_called_once_with(
            "window.location.href = arguments[0];", LOGOUT
        )

    def test_does_not_logout_from_other_origin(self):
        self.driver.current_url = "http://example.invalid/userRpm/Index.htm"
        with self.assertRaises(WanSessionUncertainError):
            self.monitor._logout(self.driver, self.wait)
        self.driver.execute_script.assert_not_called()

    def test_rejects_login_form_on_unexpected_path(self):
        self.confirm_at(BASE + "/logon/loginJump.htm")
        with self.assertRaises(TimeoutException):
            self.monitor._logout(self.driver, self.wait)
        self.driver.find_elements.assert_not_called()

    def test_rejects_login_form_on_other_origin(self):
        self.confirm_at("http://example.invalid/logon/logon.htm")
        with self.assertRaises(TimeoutException):
            self.monitor._logout(self.driver, self.wait)
        self.driver.find_elements.assert_not_called()

    def test_requires_visible_username_and_password(self):
        self.password.is_displayed.return_value = False
        self.confirm_at(LOGIN)
        with self.assertRaises(TimeoutException):
            self.monitor._logout(self.driver, self.wait)


if __name__ == "__main__":
    unittest.main()
