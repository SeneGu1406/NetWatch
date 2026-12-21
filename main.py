import argparse
from html import parser
import logging
import threading
import os

from pathlib import Path
from logging.handlers import RotatingFileHandler

from app.receiver import SyslogReceiver
from app.database import Database

from app.connectivity import ConnectivityMonitor
from app.continuous_monitor import ContinuousMonitor

from app.email_notifier import EmailConfig, EmailNotifier
from app.notification_worker import NotificationWorker

def run_components(
    receiver: SyslogReceiver,
    continuous: ContinuousMonitor,
    notification_worker: NotificationWorker,
    interval: float,
    notification_interval: float = 5
) -> None:

    stop_event = threading.Event()

    monitor_thread = threading.Thread(
        target=continuous.run,
        args=(stop_event, interval),
        name="ConnectivityMonitor"
    )

    notification_thread = threading.Thread(
        target=notification_worker.run,
        args=(stop_event, notification_interval),
        name="NotificationWorker"
    )

    threads = [
        monitor_thread,
        notification_thread
    ]

    started_threads = []

    try:

        for thread in threads:

            thread.start()
            started_threads.append(thread)

        receiver.start()

    finally:

        logging.info(
            "Iniciando encerramento do NetWatch."
        )

        stop_event.set()

        logging.info(
            "Sinal de encerramento enviado."
        )

        for thread in started_threads:

            logging.info(
                "Aguardando encerramento da thread %s.",
                thread.name
            )

            thread.join()

        logging.info("NetWatch encerrado.")

def load_email_config() -> EmailConfig:

    required_variables = [
        "NETWATCH_SMTP_HOST",
        "NETWATCH_SMTP_USERNAME",
        "NETWATCH_SMTP_PASSWORD",
        "NETWATCH_SMTP_RECIPIENT"
    ]

    missing_variables = [
        name
        for name in required_variables
        if not os.getenv(name)
    ]

    if missing_variables:

        raise ValueError(
            "Variaveis de ambiente ausentes: "
            + ", ".join(missing_variables)
        )

    return EmailConfig(
        host=os.environ["NETWATCH_SMTP_HOST"],
        port=465,
        username=os.environ["NETWATCH_SMTP_USERNAME"],
        password=os.environ["NETWATCH_SMTP_PASSWORD"],
        recipient=os.environ["NETWATCH_SMTP_RECIPIENT"],
        security="ssl"
    )

def main():

    parser = argparse.ArgumentParser(
        description="NetWatch - Network Monitoring"
    )

    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5514)
    parser.add_argument("--router", default="127.0.0.1")
    parser.add_argument("--db-path", type=Path, default=None)
    parser.add_argument("--log-dir", type=Path, default=None)

    args = parser.parse_args()

    try:

        email_config = load_email_config()

    except ValueError as exc:

        parser.error(str(exc))

    # Diretorio principal do projeto
    base_dir = Path(__file__).resolve().parent

    # Configuracao dos logs
    log_dir = args.log_dir or (base_dir / "logs")

    log_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            RotatingFileHandler(
                log_dir / "netwatch.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8"
            ),
            logging.StreamHandler()
        ]
    )

    logging.info("Iniciando NetWatch.")

    # Inicializacao do banco de dados
    db_path = args.db_path or (
    base_dir / "data" / "netwatch.db"
    )

    database = Database(db_path)

    logging.info("Banco de dados inicializado.")

    # Inicializacao do receptor Syslog
    receiver = SyslogReceiver(
        host=args.host,
        port=args.port,
        allowed_ip=args.router,
        database=database
    )

    monitor = ConnectivityMonitor(
    gateway=args.router,
    ping_host="1.1.1.1",
    dns_host="www.google.com",
    https_url="https://www.google.com"
    )

    continuous = ContinuousMonitor(
    monitor,
    database
    )

    notifier = EmailNotifier(email_config)

    notification_worker = NotificationWorker(
        database,
        notifier
    )

    run_components(
        receiver=receiver,
        continuous=continuous,
        notification_worker=notification_worker,
        interval=10,
        notification_interval=5
    )

if __name__ == "__main__":

    main()