import logging
import threading

from datetime import datetime, timezone, timedelta

from app.database import Database, PendingNotification
from app.email_notifier import EmailNotifier


logger = logging.getLogger(__name__)


class NotificationWorker:

    def __init__(
        self,
        database: Database,
        notifier: EmailNotifier,
        retry_interval: float = 60
    ):

        self.database = database
        self.notifier = notifier
        self.retry_interval = retry_interval

    def build_message(
        self,
        notification: PendingNotification
    ) -> tuple[str, str]:

        if notification.scope == "GENERAL":
            opening_title = "Falha de conectividade"
            recovery_title = "Conectividade restabelecida"
            opening_text = "O NetWatch identificou uma falha de conectividade."
            recovery_text = "O NetWatch confirmou a recuperação da conectividade."
        else:
            link = notification.scope
            if notification.provider:
                link += f" ({notification.provider})"
            opening_title = f"Falha na {link}"
            recovery_title = f"{link} restabelecida"
            opening_text = f"O NetWatch identificou uma falha na {link}."
            recovery_text = f"O NetWatch confirmou a recuperação da {link}."

        if notification.transition == "OPENED":

            subject = (
                f"[NetWatch] {opening_title} "
                f"- Incidente #{notification.incident_id}"
            )

            body = (
                f"{opening_text}\n\n"
                f"Incidente: #{notification.incident_id}\n"
                f"Status: {notification.opening_status}\n"
                f"Abertura (UTC): {notification.opened_at}\n"
            )

            if notification.recovered_at is not None:

                body += (
                    "\nO incidente já foi recuperado.\n"
                    "Esta notificação estava pendente de envio.\n"
                )

        elif notification.transition == "RECOVERED":

            opened_at = datetime.fromisoformat(
                notification.opened_at
            )

            recovered_at = datetime.fromisoformat(
                notification.recovered_at
            )

            duration = recovered_at - opened_at

            subject = (
                f"[NetWatch] {recovery_title} "
                f"- Incidente #{notification.incident_id}"
            )

            body = (
                f"{recovery_text}\n\n"
                f"Incidente: #{notification.incident_id}\n"
                f"Status inicial: {notification.opening_status}\n"
                f"Abertura (UTC): {notification.opened_at}\n"
                f"Recuperação (UTC): {notification.recovered_at}\n"
                f"Duração: {duration.total_seconds():.2f} segundos\n"
            )

        else:

            raise ValueError(
                "Unsupported notification transition"
            )

        return subject, body

    def run_once(self) -> bool:

        notification = self.database.get_next_notification()

        if notification is None:

            return False

        subject, body = self.build_message(notification)

        try:

            self.notifier.send(subject, body)

        except OSError as exc:

            retry_at = (
                datetime.now(timezone.utc)
                + timedelta(seconds=self.retry_interval)
            ).isoformat()

            error = f"{type(exc).__name__}: {exc}"[:500]

            self.database.mark_notification_failed(
                notification.id,
                error,
                retry_at
            )

            logger.warning(
                "Notification %s failed. Retry at %s. Error: %s",
                notification.id,
                retry_at,
                error
            )

        else:

            self.database.mark_notification_sent(
                notification.id
            )

            logger.info(
                "Notification %s sent successfully",
                notification.id
            )

        return True

    def run(
        self,
        stop_event: threading.Event,
        interval: float = 5
    ) -> None:

        while not stop_event.is_set():

            try:

                self.run_once()

            except Exception:

                logger.exception(
                    "Notification worker cycle failed"
                )

            if stop_event.wait(interval):

                break