import logging
import threading

from app.connectivity import ConnectivityMonitor
from app.classifier import (
    ConnectivityStatus,
    classify_connectivity
)
from app.database import Database

logger = logging.getLogger(__name__)


class ContinuousMonitor:

    def __init__(
        self,
        monitor: ConnectivityMonitor,
        database: Database | None = None
    ):

        self.monitor = monitor
        self.database = database

    def run_once(self) -> ConnectivityStatus:

        result = self.monitor.check()

        status = classify_connectivity(result)

        logger.info(
            "Connectivity status: %s",
            status.value
        )

        if self.database is not None:

            transition = self.database.save_connectivity_check(
                result,
                status
            )

            if transition is not None:

                logger.info(
                    "Incident transition: %s",
                    transition.value
                )

        return status

    def run(
        self,
        stop_event: threading.Event,
        interval: float
    ) -> None:

        while not stop_event.is_set():

            try:
                self.run_once()

            except Exception:
                logger.exception("Connectivity monitoring cycle failed")

            if stop_event.wait(interval):
                break