import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


_MAINTENANCE_COLUMNS = {
	"record_id",
	"entry_type",
	"service_date",
	"mileage",
	"maintenance_type",
	"description",
	"parts_used_json",
	"notes",
	"diagnostic_code",
	"severity",
	"created_at",
	"updated_at",
}


class VehicleHistoryDatabase:
	"""Shared SQLite connections and repeatable schema initialization."""

	def __init__(self, database_path: str | Path):
		if str(database_path) == ":memory:":
			raise ValueError("Use a file path for persistence; in-memory databases are unsupported.")
		self.path = Path(database_path)
		self.path.parent.mkdir(parents=True, exist_ok=True)
		self._initialize()

	@contextmanager
	def connection(self) -> Iterator[sqlite3.Connection]:
		connection = sqlite3.connect(self.path, timeout=5)
		try:
			connection.row_factory = sqlite3.Row
			connection.execute("PRAGMA foreign_keys = ON")
			with connection:
				yield connection
		finally:
			connection.close()

	def _initialize(self) -> None:
		with self.connection() as connection:
			connection.execute("BEGIN IMMEDIATE")
			tables = {
				row["name"]
				for row in connection.execute(
					"SELECT name FROM sqlite_master WHERE type = 'table'"
				)
			}
			if "vehicle_history" not in tables:
				_create_vehicle_history_table(connection)
			else:
				columns = {
					row["name"]: row
					for row in connection.execute("PRAGMA table_info(vehicle_history)")
				}
				if not _MAINTENANCE_COLUMNS.issubset(columns):
					raise sqlite3.DatabaseError(
						"Existing vehicle_history schema is not recognized; no data was changed."
					)
				if columns["mileage"]["notnull"]:
					_migrate_legacy_vehicle_history(connection, tables)

			_create_odometer_tables(connection)
			_create_diagnostic_event_tables(connection)
			connection.execute(
				"""
				CREATE TABLE IF NOT EXISTS extension_schema_version (
					component TEXT PRIMARY KEY,
					version INTEGER NOT NULL
				)
				"""
			)
			connection.execute(
				"""
				INSERT INTO extension_schema_version (component, version)
				VALUES ('maintenance_history', 2)
				ON CONFLICT(component) DO UPDATE SET version = excluded.version
				"""
			)
			connection.execute(
				"""
				INSERT INTO extension_schema_version (component, version)
				VALUES ('diagnostic_history', 1)
				ON CONFLICT(component) DO UPDATE SET version = excluded.version
				"""
			)


def _create_vehicle_history_table(connection: sqlite3.Connection) -> None:
	connection.execute(
		"""
		CREATE TABLE vehicle_history (
			record_id INTEGER PRIMARY KEY AUTOINCREMENT,
			entry_type TEXT NOT NULL CHECK (entry_type IN ('maintenance', 'diagnostic')),
			service_date TEXT NOT NULL,
			mileage INTEGER CHECK (mileage IS NULL OR mileage >= 0),
			maintenance_type TEXT,
			description TEXT NOT NULL,
			parts_used_json TEXT NOT NULL DEFAULT '[]',
			notes TEXT NOT NULL DEFAULT '',
			diagnostic_code TEXT,
			severity TEXT,
			created_at TEXT NOT NULL,
			updated_at TEXT NOT NULL,
			CHECK (
				(entry_type = 'maintenance'
					AND maintenance_type IS NOT NULL
					AND diagnostic_code IS NULL)
				OR
				(entry_type = 'diagnostic' AND diagnostic_code IS NOT NULL)
			)
		)
		"""
	)
	connection.execute(
		"""
		CREATE INDEX IF NOT EXISTS idx_vehicle_history_v2_date
		ON vehicle_history (entry_type, service_date, record_id)
		"""
	)


def _migrate_legacy_vehicle_history(
	connection: sqlite3.Connection,
	tables: set[str],
) -> None:
	backup_table = "vehicle_history_legacy_v1"
	if backup_table in tables:
		raise sqlite3.DatabaseError(
			"Legacy history backup already exists; refusing to replace either table."
		)
	connection.execute("ALTER TABLE vehicle_history RENAME TO vehicle_history_legacy_v1")
	_create_vehicle_history_table(connection)
	connection.execute(
		"""
		INSERT INTO vehicle_history (
			record_id, entry_type, service_date, mileage, maintenance_type,
			description, parts_used_json, notes, diagnostic_code, severity,
			created_at, updated_at
		)
		SELECT record_id, entry_type, service_date, mileage, maintenance_type,
			description, parts_used_json, notes, diagnostic_code, severity,
			created_at, updated_at
		FROM vehicle_history_legacy_v1
		"""
	)


def _create_odometer_tables(connection: sqlite3.Connection) -> None:
	connection.execute(
		"""
		CREATE TABLE IF NOT EXISTS odometer_readings (
			reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
			recorded_at TEXT NOT NULL,
			mileage INTEGER NOT NULL CHECK (mileage >= 0),
			unit TEXT NOT NULL CHECK (unit = 'km'),
			source TEXT NOT NULL CHECK (source IN ('manual', 'vehicle_telemetry')),
			note TEXT NOT NULL DEFAULT ''
		)
		"""
	)
	connection.execute(
		"""
		CREATE INDEX IF NOT EXISTS idx_odometer_readings_time
		ON odometer_readings (recorded_at, reading_id)
		"""
	)
	connection.execute(
		"""
		CREATE TABLE IF NOT EXISTS odometer_corrections (
			correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
			reading_id INTEGER NOT NULL REFERENCES odometer_readings(reading_id),
			previous_mileage INTEGER NOT NULL CHECK (previous_mileage >= 0),
			corrected_mileage INTEGER NOT NULL CHECK (corrected_mileage >= 0),
			corrected_at TEXT NOT NULL,
			reason TEXT NOT NULL
		)
		"""
	)
	connection.execute(
		"""
		CREATE INDEX IF NOT EXISTS idx_odometer_corrections_reading
		ON odometer_corrections (reading_id, correction_id)
		"""
	)


def _create_diagnostic_event_tables(connection: sqlite3.Connection) -> None:
	connection.execute(
		"""
		CREATE TABLE IF NOT EXISTS diagnostic_events (
			event_id TEXT PRIMARY KEY,
			event_type TEXT NOT NULL CHECK (length(event_type) BETWEEN 1 AND 64),
			severity TEXT NOT NULL CHECK (
				severity IN ('INFO', 'WARNING', 'ERROR', 'CRITICAL')
			),
			diagnostic_code TEXT NOT NULL CHECK (
				length(diagnostic_code) BETWEEN 1 AND 64
			),
			title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 160),
			description TEXT NOT NULL CHECK (length(description) BETWEEN 1 AND 4000),
			source_id TEXT NOT NULL CHECK (length(source_id) BETWEEN 1 AND 128),
			created_at TEXT NOT NULL,
			related_measurement_id TEXT,
			measurement_value_json TEXT,
			measurement_unit TEXT,
			metadata_json TEXT NOT NULL,
			CHECK (
				(measurement_value_json IS NULL) = (measurement_unit IS NULL)
			)
		)
		"""
	)
	connection.execute(
		"""
		CREATE INDEX IF NOT EXISTS idx_diagnostic_events_created_at
		ON diagnostic_events (created_at, event_id)
		"""
	)
	connection.execute(
		"""
		CREATE INDEX IF NOT EXISTS idx_diagnostic_events_severity
		ON diagnostic_events (severity, created_at, event_id)
		"""
	)
	connection.execute(
		"""
		CREATE INDEX IF NOT EXISTS idx_diagnostic_events_source
		ON diagnostic_events (source_id, created_at, event_id)
		"""
	)
	connection.execute(
		"""
		CREATE INDEX IF NOT EXISTS idx_diagnostic_events_code
		ON diagnostic_events (diagnostic_code, created_at, event_id)
		"""
	)
	connection.execute(
		"""
		CREATE TABLE IF NOT EXISTS diagnostic_event_lifecycle (
			transition_id INTEGER PRIMARY KEY AUTOINCREMENT,
			event_id TEXT NOT NULL REFERENCES diagnostic_events(event_id),
			previous_status TEXT CHECK (
				previous_status IS NULL OR
				previous_status IN ('active', 'acknowledged', 'resolved')
			),
			new_status TEXT NOT NULL CHECK (
				new_status IN ('active', 'acknowledged', 'resolved')
			),
			changed_at TEXT NOT NULL
		)
		"""
	)
	connection.execute(
		"""
		CREATE INDEX IF NOT EXISTS idx_diagnostic_event_lifecycle_event
		ON diagnostic_event_lifecycle (event_id, transition_id)
		"""
	)
	connection.execute(
		"""
		CREATE TRIGGER IF NOT EXISTS trg_diagnostic_events_no_update
		BEFORE UPDATE ON diagnostic_events
		BEGIN
			SELECT RAISE(ABORT, 'Diagnostic event records are immutable.');
		END
		"""
	)
	connection.execute(
		"""
		CREATE TRIGGER IF NOT EXISTS trg_diagnostic_events_no_delete
		BEFORE DELETE ON diagnostic_events
		BEGIN
			SELECT RAISE(ABORT, 'Diagnostic event records cannot be deleted.');
		END
		"""
	)
	connection.execute(
		"""
		CREATE TRIGGER IF NOT EXISTS trg_diagnostic_event_lifecycle_no_update
		BEFORE UPDATE ON diagnostic_event_lifecycle
		BEGIN
			SELECT RAISE(ABORT, 'Diagnostic event lifecycle history is append-only.');
		END
		"""
	)
	connection.execute(
		"""
		CREATE TRIGGER IF NOT EXISTS trg_diagnostic_event_lifecycle_no_delete
		BEFORE DELETE ON diagnostic_event_lifecycle
		BEGIN
			SELECT RAISE(ABORT, 'Diagnostic event lifecycle history cannot be deleted.');
		END
		"""
	)
	connection.execute(
		"""
		CREATE TRIGGER IF NOT EXISTS trg_diagnostic_event_lifecycle_guard
		BEFORE INSERT ON diagnostic_event_lifecycle
		BEGIN
			SELECT CASE
				WHEN NOT EXISTS (
					SELECT 1 FROM diagnostic_events WHERE event_id = NEW.event_id
				)
				THEN RAISE(ABORT, 'Diagnostic event does not exist.')
			END;
			SELECT CASE
				WHEN NOT EXISTS (
					SELECT 1 FROM diagnostic_event_lifecycle WHERE event_id = NEW.event_id
				)
				AND (
					NEW.previous_status IS NOT NULL
					OR NEW.new_status != 'active'
					OR NEW.changed_at != (
						SELECT created_at FROM diagnostic_events WHERE event_id = NEW.event_id
					)
				)
				THEN RAISE(ABORT, 'First lifecycle state must be active at creation.')
			END;
			SELECT CASE
				WHEN EXISTS (
					SELECT 1 FROM diagnostic_event_lifecycle WHERE event_id = NEW.event_id
				)
				AND NEW.previous_status IS NOT (
					SELECT new_status
					FROM diagnostic_event_lifecycle
					WHERE event_id = NEW.event_id
					ORDER BY transition_id DESC
					LIMIT 1
				)
				THEN RAISE(ABORT, 'Diagnostic lifecycle previous state is inconsistent.')
			END;
			SELECT CASE
				WHEN EXISTS (
					SELECT 1 FROM diagnostic_event_lifecycle WHERE event_id = NEW.event_id
				)
				AND NOT (
					(NEW.previous_status = 'active'
						AND NEW.new_status IN ('acknowledged', 'resolved'))
					OR (NEW.previous_status = 'acknowledged'
						AND NEW.new_status = 'resolved')
				)
				THEN RAISE(ABORT, 'Diagnostic lifecycle transition is invalid.')
			END;
			SELECT CASE
				WHEN EXISTS (
					SELECT 1 FROM diagnostic_event_lifecycle WHERE event_id = NEW.event_id
				)
				AND NEW.changed_at < (
					SELECT changed_at
					FROM diagnostic_event_lifecycle
					WHERE event_id = NEW.event_id
					ORDER BY transition_id DESC
					LIMIT 1
				)
				THEN RAISE(ABORT, 'Diagnostic lifecycle timestamp is out of order.')
			END;
		END
		"""
	)
