import logging
import threading

from app.connectivity import ConnectivityMonitor
from app.classifier import (
    ConnectivityStatus,
    classify_connectivity
)

logger = logging.getLogger(__name__)


class ContinuousMonitor:

    def __init__(self, monitor: ConnectivityMonitor):
        self.monitor = monitor

    def run_once(self) -> ConnectivityStatus:

        result = self.monitor.check()

        status = classify_connectivity(result)

        logger.info("Connectivity status: %s", status.value)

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