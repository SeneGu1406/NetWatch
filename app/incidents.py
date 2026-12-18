from dataclasses import dataclass
from enum import Enum

from app.classifier import ConnectivityStatus


class IncidentTransition(Enum):

    OPENED = "OPENED"
    RECOVERED = "RECOVERED"


@dataclass(frozen=True)
class IncidentState:

    is_open: bool = False
    failure_count: int = 0
    healthy_count: int = 0

def evaluate_incident(
    state: IncidentState,
    status: ConnectivityStatus
) -> tuple[IncidentState, IncidentTransition | None]:

    if status is ConnectivityStatus.UNKNOWN:

        return IncidentState(
            is_open=state.is_open
        ), None

    if state.is_open:

        if status is not ConnectivityStatus.HEALTHY:

            return IncidentState(
                is_open=True
            ), None

        healthy_count = state.healthy_count + 1

        if healthy_count >= 2:

            return (
                IncidentState(),
                IncidentTransition.RECOVERED
            )

        return IncidentState(
            is_open=True,
            healthy_count=healthy_count
        ), None

    if status is ConnectivityStatus.HEALTHY:

        return IncidentState(), None

    failure_count = state.failure_count + 1

    if failure_count >= 2:

        return (
            IncidentState(is_open=True),
            IncidentTransition.OPENED
        )

    return IncidentState(
        failure_count=failure_count
    ), None