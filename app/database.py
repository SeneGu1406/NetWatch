import sqlite3


from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone

from app.parser import SyslogEvent

from app.connectivity import ConnectivityResult
from app.classifier import ConnectivityStatus
from app.wan_parser import WanObservation, WanStatus

from app.incidents import (
    IncidentState,
    IncidentTransition,
    evaluate_incident
)

from dataclasses import dataclass

@dataclass(frozen=True)
class PendingNotification:

    id: int
    incident_id: int
    transition: str
    created_at: str
    attempt_count: int
    opened_at: str
    opening_status: str
    recovered_at: str | None
    scope: str = "GENERAL"
    provider: str | None = None

class Database:

    def __init__(self, db_path):

        self.db_path = Path(db_path)

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.initialize()

    def initialize(self):

        with closing(
            sqlite3.connect(self.db_path)
        ) as connection, connection:

            connection.executescript("""

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    received_at TEXT NOT NULL,
                    source_ip TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    interface TEXT,
                    status TEXT,
                    raw_message TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS wan_status (
                    interface TEXT PRIMARY KEY,
                    provider TEXT,
                    status TEXT NOT NULL DEFAULT 'UNKNOWN',
                    last_change TEXT
                );

                INSERT OR IGNORE INTO wan_status
                    (interface, status)
                VALUES
                    ('WAN1', 'UNKNOWN'),
                    ('WAN2', 'UNKNOWN');

                CREATE TABLE IF NOT EXISTS connectivity_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                checked_at TEXT NOT NULL,
                gateway INTEGER,
                internet_ping INTEGER,
                dns INTEGER NOT NULL,
                https INTEGER NOT NULL,
                status TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS connectivity_incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                opened_at TEXT NOT NULL,
                opening_status TEXT NOT NULL,
                recovered_at TEXT,
                scope TEXT NOT NULL DEFAULT 'GENERAL'
                    CHECK (scope IN ('GENERAL', 'WAN1', 'WAN2'))
                );

                CREATE TABLE IF NOT EXISTS connectivity_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                active_incident_id INTEGER,
                failure_count INTEGER NOT NULL DEFAULT 0,
                healthy_count INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (active_incident_id)
                    REFERENCES connectivity_incidents(id)
                );

                INSERT OR IGNORE INTO connectivity_state (id)
                VALUES (1);

                CREATE TABLE IF NOT EXISTS wan_checks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    checked_at TEXT NOT NULL,
                    interface TEXT NOT NULL CHECK (interface IN ('WAN1', 'WAN2')),
                    status TEXT NOT NULL,
                    raw_status TEXT,
                    query_error TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_wan_checks_interface_id
                ON wan_checks (interface, id);

                CREATE TABLE IF NOT EXISTS wan_incident_state (
                    interface TEXT PRIMARY KEY CHECK (interface IN ('WAN1', 'WAN2')),
                    active_incident_id INTEGER,
                    failure_count INTEGER NOT NULL DEFAULT 0,
                    healthy_count INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (active_incident_id)
                        REFERENCES connectivity_incidents(id)
                );

                INSERT OR IGNORE INTO wan_incident_state (interface)
                VALUES ('WAN1'), ('WAN2');

                CREATE TABLE IF NOT EXISTS notification_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id INTEGER NOT NULL,
                transition TEXT NOT NULL,
                created_at TEXT NOT NULL,
                sent_at TEXT,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                next_attempt_at TEXT NOT NULL,
                last_error TEXT,
                UNIQUE (incident_id, transition),
                FOREIGN KEY (incident_id)
                    REFERENCES connectivity_incidents(id)
                );
            """)

            # Migração idempotente: preserva os incidentes e a fila existentes.
            connection.execute("BEGIN IMMEDIATE")
            columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(connectivity_incidents)"
                )
            }
            if "scope" not in columns:
                connection.execute("""
                    ALTER TABLE connectivity_incidents
                    ADD COLUMN scope TEXT NOT NULL DEFAULT 'GENERAL'
                        CHECK (scope IN ('GENERAL', 'WAN1', 'WAN2'))
                """)

    def save_event(
        self,
        event: SyslogEvent,
        source_ip: str,
        received_at: str | None = None
    ):

        if received_at is None:

            received_at = datetime.now(
                timezone.utc
            ).isoformat()

        with closing(
            sqlite3.connect(self.db_path)
        ) as connection, connection:

            connection.execute("""

                INSERT INTO events (
                    received_at,
                    source_ip,
                    severity,
                    event_type,
                    interface,
                    status,
                    raw_message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)

            """, (
                received_at,
                source_ip,
                event.severity,
                event.event_type,
                event.interface,
                event.status,
                event.raw_message
            ))

            if (
                event.event_type == "WAN_STATUS"
                and event.interface in ("WAN1", "WAN2")
                and event.status in ("ONLINE", "OFFLINE")
            ):

                connection.execute("""

                    UPDATE wan_status

                    SET status = ?,
                        last_change = ?

                    WHERE interface = ?
                      AND status <> ?

                """, (
                    event.status,
                    received_at,
                    event.interface,
                    event.status
                ))

    def save_connectivity_check(
        self,
        result: ConnectivityResult,
        status: ConnectivityStatus,
        checked_at: str | None = None
    ) -> IncidentTransition | None:

        if checked_at is None:

            checked_at = datetime.now(
                timezone.utc
            ).isoformat()

        with closing(
            sqlite3.connect(self.db_path, timeout=10)
        ) as connection, connection:

            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE")

            connection.execute("""
                INSERT INTO connectivity_checks (
                    checked_at,
                    gateway,
                    internet_ping,
                    dns,
                    https,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                checked_at,
                result.gateway,
                result.internet_ping,
                result.dns,
                result.https,
                status.value
            ))

            row = connection.execute("""
                SELECT
                    active_incident_id,
                    failure_count,
                    healthy_count
                FROM connectivity_state
                WHERE id = 1
            """).fetchone()

            incident_id, failure_count, healthy_count = row

            state = IncidentState(
                is_open=incident_id is not None,
                failure_count=failure_count,
                healthy_count=healthy_count
            )

            new_state, transition, incident_id = self._apply_incident_transition(
                connection,
                state,
                incident_id,
                status,
                status.value,
                "GENERAL",
                checked_at
            )

            connection.execute("""
                UPDATE connectivity_state
                SET active_incident_id = ?,
                    failure_count = ?,
                    healthy_count = ?
                WHERE id = 1
            """, (
                incident_id if new_state.is_open else None,
                new_state.failure_count,
                new_state.healthy_count
            ))

        return transition

    @staticmethod
    def _apply_incident_transition(
        connection: sqlite3.Connection,
        state: IncidentState,
        incident_id: int | None,
        health_status: ConnectivityStatus,
        opening_status: str,
        scope: str,
        checked_at: str
    ) -> tuple[IncidentState, IncidentTransition | None, int | None]:

        new_state, transition = evaluate_incident(state, health_status)

        if transition is IncidentTransition.OPENED:
            cursor = connection.execute("""
                INSERT INTO connectivity_incidents (
                    opened_at, opening_status, scope
                )
                VALUES (?, ?, ?)
            """, (checked_at, opening_status, scope))
            incident_id = cursor.lastrowid

        elif transition is IncidentTransition.RECOVERED:
            connection.execute("""
                UPDATE connectivity_incidents
                SET recovered_at = ?
                WHERE id = ? AND scope = ?
            """, (checked_at, incident_id, scope))

        if transition is not None:
            connection.execute("""
                INSERT INTO notification_outbox (
                    incident_id, transition, created_at, next_attempt_at
                )
                VALUES (?, ?, ?, ?)
            """, (
                incident_id, transition.value, checked_at, checked_at
            ))

        return (
            new_state,
            transition,
            incident_id if new_state.is_open else None
        )

    @staticmethod
    def _wan_health_status(status: WanStatus) -> ConnectivityStatus:
        # Traduz apenas para a máquina de estados compartilhada.
        # O diagnóstico original da WAN é preservado no banco.
        if status is WanStatus.ONLINE:
            return ConnectivityStatus.HEALTHY

        if status in (
            WanStatus.LINK_DOWN,
            WanStatus.PARAMETERS_FAILURE,
            WanStatus.DETECTION_FAILURE
        ):
            return ConnectivityStatus.INTERNET_FAILURE

        if status is WanStatus.DNS_FAILURE:
            return ConnectivityStatus.DEGRADED

        # UNKNOWN, PORT_DISABLED e DETECTION_DISABLED não comprovam
        # falha ou recuperação. Interrompem a sequência de confirmação.
        return ConnectivityStatus.UNKNOWN

    def set_wan_provider(self, interface: str, provider: str) -> None:
        if interface not in ("WAN1", "WAN2") or not provider.strip():
            raise ValueError("Invalid WAN interface or provider")

        with closing(
            sqlite3.connect(self.db_path, timeout=10)
        ) as connection, connection:
            connection.execute("""
                UPDATE wan_status
                SET provider = ?
                WHERE interface = ?
            """, (provider.strip(), interface))

    def save_wan_checks(
        self,
        observations: dict[str, WanObservation],
        checked_at: str | None = None
    ) -> dict[str, IncidentTransition | None]:
        return self._save_wan_checks(observations, checked_at)

    def save_wan_query_failure(
        self,
        checked_at: str | None = None
    ) -> dict[str, IncidentTransition | None]:
        # Uma falha ao consultar o equipamento não prova queda das WANs.
        # Registra a tentativa e interrompe contagens consecutivas.
        observations = {
            interface: WanObservation(interface, WanStatus.UNKNOWN, "")
            for interface in ("WAN1", "WAN2")
        }
        return self._save_wan_checks(
            observations, checked_at, query_error="WAN_QUERY_FAILED"
        )

    def _save_wan_checks(
        self,
        observations: dict[str, WanObservation],
        checked_at: str | None,
        query_error: str | None = None
    ) -> dict[str, IncidentTransition | None]:
        if set(observations) != {"WAN1", "WAN2"}:
            raise ValueError("A WAN check must contain WAN1 and WAN2")

        for interface, observation in observations.items():
            if (
                not isinstance(observation, WanObservation)
                or observation.interface != interface
                or not isinstance(observation.status, WanStatus)
                or not isinstance(observation.raw_status, str)
            ):
                raise ValueError("Invalid WAN observation")

        if checked_at is None:
            checked_at = datetime.now(timezone.utc).isoformat()

        transitions = {}

        with closing(
            sqlite3.connect(self.db_path, timeout=10)
        ) as connection, connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE")

            for interface in ("WAN1", "WAN2"):
                observation = observations[interface]

                connection.execute("""
                    INSERT INTO wan_checks (
                        checked_at, interface, status, raw_status, query_error
                    )
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    checked_at, interface, observation.status.value,
                    observation.raw_status if query_error is None else None,
                    query_error
                ))

                incident_id, failure_count, healthy_count = connection.execute("""
                    SELECT active_incident_id, failure_count, healthy_count
                    FROM wan_incident_state
                    WHERE interface = ?
                """, (interface,)).fetchone()

                state = IncidentState(
                    is_open=incident_id is not None,
                    failure_count=failure_count,
                    healthy_count=healthy_count
                )

                new_state, transition, incident_id = self._apply_incident_transition(
                    connection,
                    state,
                    incident_id,
                    self._wan_health_status(observation.status),
                    observation.status.value,
                    interface,
                    checked_at
                )

                connection.execute("""
                    UPDATE wan_incident_state
                    SET active_incident_id = ?,
                        failure_count = ?,
                        healthy_count = ?
                    WHERE interface = ?
                """, (
                    incident_id, new_state.failure_count,
                    new_state.healthy_count, interface
                ))

                transitions[interface] = transition

        return transitions

    def get_next_notification(
        self,
        now: str | None = None
    ) -> PendingNotification | None:

        if now is None:

            now = datetime.now(
                timezone.utc
            ).isoformat()

        with closing(
            sqlite3.connect(self.db_path, timeout=10)
        ) as connection:

            row = connection.execute("""
                SELECT
                    o.id,
                    o.incident_id,
                    o.transition,
                    o.created_at,
                    o.attempt_count,
                    i.opened_at,
                    i.opening_status,
                    i.recovered_at,
                    i.scope,
                    w.provider

                FROM notification_outbox AS o

                INNER JOIN connectivity_incidents AS i
                    ON i.id = o.incident_id

                LEFT JOIN wan_status AS w
                    ON w.interface = i.scope

                WHERE o.sent_at IS NULL
                  AND o.next_attempt_at <= ?

                  AND NOT EXISTS (
                      SELECT 1
                      FROM notification_outbox AS previous
                      WHERE previous.incident_id = o.incident_id
                        AND previous.id < o.id
                        AND previous.sent_at IS NULL
                  )

                ORDER BY o.id

                LIMIT 1
            """, (now,)).fetchone()

        if row is None:

            return None

        return PendingNotification(*row)

    def mark_notification_sent(
        self,
        notification_id: int
    ) -> None:

        sent_at = datetime.now(
            timezone.utc
        ).isoformat()

        with closing(
            sqlite3.connect(self.db_path, timeout=10)
        ) as connection, connection:

            connection.execute("""
                UPDATE notification_outbox

                SET sent_at = ?,
                    attempt_count = attempt_count + 1,
                    last_error = NULL

                WHERE id = ?
                  AND sent_at IS NULL
            """, (
                sent_at,
                notification_id
            ))

    def mark_notification_failed(
        self,
        notification_id: int,
        error: str,
        retry_at: str
    ) -> None:

        with closing(
            sqlite3.connect(self.db_path, timeout=10)
        ) as connection, connection:

            connection.execute("""
                UPDATE notification_outbox

                SET attempt_count = attempt_count + 1,
                    last_error = ?,
                    next_attempt_at = ?

                WHERE id = ?
                  AND sent_at IS NULL
            """, (
                error,
                retry_at,
                notification_id
            ))