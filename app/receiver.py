import socket
import logging

from app.parser import SyslogParser


class SyslogReceiver:

    def __init__(self, host, port, allowed_ip):

        self.host = host
        self.port = port
        self.allowed_ip = allowed_ip

        self.parser = SyslogParser()

    def start(self):

        with socket.socket(
            socket.AF_INET,
            socket.SOCK_DGRAM
        ) as server:

            server.bind((self.host, self.port))

            logging.info(
                "Receptor Syslog iniciado em %s:%s",
                self.host,
                self.port
            )

            try:

                while True:

                    data, address = server.recvfrom(65535)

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

            except KeyboardInterrupt:

                logging.info("Receptor Syslog encerrado.")