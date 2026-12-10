import sqlite3

from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone

from app.parser import SyslogEvent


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