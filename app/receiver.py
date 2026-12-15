import socket
import logging
import time
import sqlite3


from app.parser import SyslogParser


class SyslogReceiver:

    def __init__(self, host, port, allowed_ip, database):

        self.host = host
        self.port = port
        self.allowed_ip = allowed_ip

        self.database = database
        self.parser = SyslogParser()

    def start(self):

        with socket.socket(
            socket.AF_INET,
            socket.SOCK_DGRAM
        ) as server:

            server.bind((self.host, self.port))
            server.setblocking(False)

            logging.info(
                "Receptor Syslog iniciado em %s:%s",
                self.host,
                self.port
            )

            try:

                while True:

                    try:
                        data, address = server.recvfrom(65535)

                    except BlockingIOError:
                        time.sleep(0.1)
                        continue

                    source_ip = address[0]

                    if source_ip != self.allowed_ip:
                        continue

                    message = data.decode(
                        "utf-8",
                        errors="replace"
                    )

                    message = " ".join(message.split())

                    logging.info(
                        "%s | %s",
                        source_ip,
                        message
                    )

                    event = self.parser.parse(message)

                    logging.info(
                        "Evento: %s | Severidade: %s | "
                        "Interface: %s | Status: %s",
                        event.event_type,
                        event.severity,
                        event.interface or "-",
                        event.status or "-"
                    )

                    try:

                        self.database.save_event(
                            event,
                            source_ip
                        )

                        logging.info(
                            "Evento salvo no banco de dados."
                        )

                    except sqlite3.Error:

                        logging.exception(
                            "Falha ao salvar evento no banco."
                        )

            except KeyboardInterrupt:

                logging.info("Receptor Syslog encerrado.")