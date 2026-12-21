import unittest

from unittest.mock import patch, ANY

from app.email_notifier import (
    EmailConfig,
    EmailNotifier
)


class TestEmailNotifier(unittest.TestCase):

    def test_send_email_using_ssl(self):

        config = EmailConfig(
            host="smtp.example.com",
            port=465,
            username="netwatch@example.com",
            password="test-password",
            recipient="recipient@example.com"
        )

        notifier = EmailNotifier(config)

        with patch(
            "app.email_notifier.smtplib.SMTP_SSL"
        ) as mock_smtp:

            server = (
                mock_smtp.return_value
                .__enter__.return_value
            )

            notifier.send(
                "NetWatch - Test",
                "Test notification"
            )

        mock_smtp.assert_called_once_with(
            config.host,
            config.port,
            timeout=config.timeout,
            context=ANY
        )

        server.login.assert_called_once_with(
            config.username,
            config.password
        )

        server.send_message.assert_called_once()

        message = server.send_message.call_args.args[0]

        self.assertEqual(
            message["Subject"],
            "NetWatch - Test"
        )

        self.assertEqual(
            message["From"],
            config.username
        )

        self.assertEqual(
            message["To"],
            config.recipient
        )

        self.assertEqual(
            message.get_content().strip(),
            "Test notification"
        )

    def test_propagates_connection_error(self):

        config = EmailConfig(
            host="smtp.example.com",
            port=465,
            username="netwatch@example.com",
            password="test-password",
            recipient="recipient@example.com"
        )

        notifier = EmailNotifier(config)

        with patch(
            "app.email_notifier.smtplib.SMTP_SSL"
        ) as mock_smtp:

            mock_smtp.side_effect = ConnectionError(
                "SMTP unavailable"
            )

            with self.assertRaises(ConnectionError):

                notifier.send(
                    "NetWatch - Test",
                    "Test notification"
                )

if __name__ == "__main__":
    unittest.main()