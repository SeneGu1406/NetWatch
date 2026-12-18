import smtplib
import ssl

from dataclasses import dataclass, field
from email.message import EmailMessage


@dataclass(frozen=True)
class EmailConfig:

    host: str
    port: int
    username: str
    password: str = field(repr=False)
    recipient: str
    security: str = "ssl"
    timeout: float = 10

class EmailNotifier:

    def __init__(self, config: EmailConfig):

        self.config = config

    def send(
        self,
        subject: str,
        body: str
    ) -> None:

        message = EmailMessage()

        message["From"] = self.config.username
        message["To"] = self.config.recipient
        message["Subject"] = subject

        message.set_content(body)

        context = ssl.create_default_context()

        if self.config.security == "ssl":

            client = smtplib.SMTP_SSL(
                self.config.host,
                self.config.port,
                timeout=self.config.timeout,
                context=context
            )

        elif self.config.security == "starttls":

            client = smtplib.SMTP(
                self.config.host,
                self.config.port,
                timeout=self.config.timeout
            )

        else:

            raise ValueError(
                "Unsupported SMTP security mode"
            )

        with client as smtp:

            if self.config.security == "starttls":

                smtp.starttls(context=context)

            smtp.login(
                self.config.username,
                self.config.password
            )

            smtp.send_message(message)