import logging
import sqlite3
import threading

from app.database import Database
from app.wan_monitor import (
    WanMonitor,
    WanMonitorError,
    WanSessionUncertainError
)

logger = logging.getLogger(__name__)


class WanContinuousMonitor:

    def __init__(
        self,
        monitor: WanMonitor,
        database: Database,
        retry_interval: float = 300
    ):
        self.monitor = monitor
        self.database = database
        self.retry_interval = retry_interval

    def run_once(self) -> bool:
        try:
            observations = self.monitor.check()

        except WanSessionUncertainError:
            # Se nem o registro de falha puder ser salvo, a pausa de
            # segurança continua obrigatória.
            try:
                self.database.save_wan_query_failure()
            except sqlite3.Error:
                logger.error("Falha ao registrar consulta WAN inconclusiva.")
            raise

        except WanMonitorError:
            self.database.save_wan_query_failure()
            logger.warning(
                "Consulta WAN falhou; estado inconclusivo, sem confirmar queda."
            )
            return False

        transitions = self.database.save_wan_checks(observations)

        for interface, observation in observations.items():
            logger.info(
                "WAN %s: %s", interface, observation.status.value
            )

            transition = transitions[interface]
            if transition is not None:
                logger.info(
                    "WAN incident: %s | %s", interface, transition.value
                )

        return True

    def run(
        self,
        stop_event: threading.Event,
        interval: float = 120
    ) -> None:
        while not stop_event.is_set():
            try:
                success = self.run_once()

            except WanSessionUncertainError:
                logger.critical(
                    "Monitor WAN pausado: encerramento da sessão não "
                    "confirmado. Verifique o roteador antes de reiniciar."
                )
                return

            except sqlite3.Error:
                logger.error("Falha de banco de dados no monitor WAN.")
                success = False

            except Exception:
                # Não exponha informações da sessão administrativa no log.
                logger.critical(
                    "Monitor WAN pausado por erro inesperado. "
                    "Verifique antes de reiniciar."
                )
                return

            delay = interval if success else max(interval, self.retry_interval)

            if stop_event.wait(delay):
                break
