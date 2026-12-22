import argparse
import ipaddress
import math
import logging
import threading
import os

from pathlib import Path
from typing import TYPE_CHECKING
from logging.handlers import RotatingFileHandler

from app.receiver import SyslogReceiver
from app.database import Database

from app.connectivity import ConnectivityMonitor
from app.continuous_monitor import ContinuousMonitor

from app.email_notifier import EmailConfig, EmailNotifier
from app.notification_worker import NotificationWorker

if TYPE_CHECKING:
    from app.wan_continuous_monitor import WanContinuousMonitor


def run_components(
    receiver: SyslogReceiver,
    continuous: ContinuousMonitor,
    notification_worker: NotificationWorker,
    interval: float,
    notification_interval: float = 5,
    wan_continuous: "WanContinuousMonitor | None" = None,
    wan_interval: float = 120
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

    if wan_continuous is not None:
        threads.append(
            threading.Thread(
                target=wan_continuous.run,
                args=(stop_event, wan_interval),
                name="WanMonitor"
            )
        )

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

def load_router_credentials() -> tuple[str, str]:
    variables = [
        "NETWATCH_ROUTER_USERNAME",
        "NETWATCH_ROUTER_PASSWORD"
    ]

    missing = [name for name in variables if not os.getenv(name)]
    if missing:
        raise ValueError(
            "Variaveis de ambiente ausentes: " + ", ".join(missing)
        )

    return (
        os.environ["NETWATCH_ROUTER_USERNAME"],
        os.environ["NETWATCH_ROUTER_PASSWORD"]
    )


def validate_wan_settings(router: str, interval: float) -> None:
    try:
        address = ipaddress.IPv4Address(router)
    except ValueError:
        raise ValueError("Informe o IPv4 local do roteador em --router.") from None

    local_networks = (
        ipaddress.IPv4Network("10.0.0.0/8"),
        ipaddress.IPv4Network("172.16.0.0/12"),
        ipaddress.IPv4Network("192.168.0.0/16")
    )

    if not any(address in network for network in local_networks):
        raise ValueError("O monitor WAN exige um IPv4 de rede privada.")

    if not math.isfinite(interval) or interval < 60:
        raise ValueError("--wan-interval deve ser de pelo menos 60 segundos.")


def main():

    parser = argparse.ArgumentParser(
        description="NetWatch - Network Monitoring"
    )

    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5514)
    parser.add_argument("--router", default="127.0.0.1")
    parser.add_argument("--db-path", type=Path, default=None)
    parser.add_argument("--log-dir", type=Path, default=None)

    parser.add_argument("--enable-wan-monitor", action="store_true")
    parser.add_argument("--wan-interval", type=float, default=120)
    parser.add_argument("--wan-visible", action="store_true")
    parser.add_argument("--wan1-provider")
    parser.add_argument("--wan2-provider")

    args = parser.parse_args()

    try:

        email_config = load_email_config()

        if args.enable_wan_monitor:
            validate_wan_settings(args.router, args.wan_interval)
            router_username, router_password = load_router_credentials()

            for provider in (args.wan1_provider, args.wan2_provider):
                if provider is not None and not provider.strip():
                    raise ValueError("O nome da operadora não pode ser vazio.")

    except ValueError as exc:

        parser.error(str(exc))

    if args.enable_wan_monitor:
        try:
            from app.wan_monitor import WanMonitor, create_chrome_driver
            from app.wan_continuous_monitor import WanContinuousMonitor
        except ModuleNotFoundError as exc:
            if exc.name == "selenium":
                parser.error("Instale o Selenium no ambiente virtual.")
            raise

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

    wan_continuous = None

    if args.enable_wan_monitor:
        # Não é preciso abrir janelas nem fornecer senhas pela linha de comando.
        if args.wan1_provider is not None:
            database.set_wan_provider("WAN1", args.wan1_provider)
        if args.wan2_provider is not None:
            database.set_wan_provider("WAN2", args.wan2_provider)

        wan_monitor = WanMonitor(
            base_url=f"http://{args.router}",
            username=router_username,
            password=router_password,
            driver_factory=lambda: create_chrome_driver(
                headless=not args.wan_visible
            )
        )
        wan_continuous = WanContinuousMonitor(wan_monitor, database)

        logging.info(
            "Monitor WAN habilitado. Intervalo: %s segundos.",
            args.wan_interval
        )

    run_components(
        receiver=receiver,
        continuous=continuous,
        notification_worker=notification_worker,
        interval=10,
        notification_interval=5,
        wan_continuous=wan_continuous,
        wan_interval=args.wan_interval
    )

if __name__ == "__main__":

    main()