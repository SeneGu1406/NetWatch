import argparse
import logging
import threading


from pathlib import Path
from logging.handlers import RotatingFileHandler

from app.receiver import SyslogReceiver
from app.database import Database

from app.connectivity import ConnectivityMonitor
from app.continuous_monitor import ContinuousMonitor

def run_components(
    receiver: SyslogReceiver,
    continuous: ContinuousMonitor,
    interval: float
) -> None:

    stop_event = threading.Event()

    monitor_thread = threading.Thread(
        target=continuous.run,
        args=(stop_event, interval),
        name="ConnectivityMonitor"
    )

    monitor_thread.start()

    try:
        receiver.start()

    finally:
        logging.info("Iniciando encerramento do NetWatch.")

        stop_event.set()

        logging.info("Sinal de encerramento enviado.")

        logging.info("Aguardando encerramento da thread.")

        monitor_thread.join()

        logging.info("Thread de monitoramento encerrada.")

        logging.info("NetWatch encerrado.")

def main():

    parser = argparse.ArgumentParser(
        description="NetWatch - Network Monitoring"
    )

    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5514)
    parser.add_argument("--router", default="127.0.0.1")

    args = parser.parse_args()

    # Diretorio principal do projeto
    base_dir = Path(__file__).resolve().parent

    # Configuracao dos logs
    log_dir = base_dir / "logs"

    log_dir.mkdir(exist_ok=True)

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
    db_path = base_dir / "data" / "netwatch.db"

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

    run_components(receiver, continuous, 10)

if __name__ == "__main__":

    main()