"""SQLite persistence for immutable diagnostic events and lifecycle history."""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

try:
	from maintenance_history.database import VehicleHistoryDatabase
except ModuleNotFoundError as error:
	if error.name != "maintenance_history":
		raise
	from ..maintenance_history.database import VehicleHistoryDatabase

from .models import (
	_DIAGNOSTIC_CODE_PATTERN,
	_IDENTIFIER_PATTERN,
	DiagnosticEvent,
	DiagnosticEventInput,
	DiagnosticEventLifecycleEntry,
	DiagnosticSeverity,
	EventLifecycleStatus,
	_normalize_timestamp,
	_serialize_metadata,
	_validate_enum,
	_validate_pattern,
)


class EventNotFoundError(LookupError):
	"""Raised when a lifecycle operation targets a missing diagnostic event."""


class InvalidLifecycleTransitionError(ValueError):
	"""Raised when a lifecycle operation is not allowed from the current state."""


class DiagnosticEventReader:
	"""Read-only query facade suitable for future assistant/UI integrations."""

	def __init__(self, database: VehicleHistoryDatabase):
		if not isinstance(database, VehicleHistoryDatabase):
			raise TypeError("A VehicleHistoryDatabase is required.")
		self._database = database

	def get_event(self, event_id: str) -> DiagnosticEvent | None:
		event_id = _validate_event_id(event_id)
		with self._database.connection() as connection:
			return _event_from_connection(connection, event_id)

	def get_lifecycle_history(
		self,
		event_id: str,
	) -> tuple[DiagnosticEventLifecycleEntry, ...]:
		event_id = _validate_event_id(event_id)
		with self._database.connection() as connection:
			exists = connection.execute(
				"SELECT 1 FROM diagnostic_events WHERE event_id = ?",
				(event_id,),
			).fetchone()
			if exists is None:
				raise EventNotFoundError(f"Diagnostic event {event_id} does not exist.")
			return _lifecycle_from_connection(connection, event_id)

	def list_events(
		self,
		limit: int = 100,
		offset: int = 0,
		*,
		severity: DiagnosticSeverity | str | None = None,
		source_id: str | None = None,
		diagnostic_code: str | None = None,
		status: EventLifecycleStatus | str | None = None,
		newest_first: bool = True,
	) -> list[DiagnosticEvent]:
		_validate_page(limit, offset, newest_first)
		severity_filter = (
			_validate_enum(severity, DiagnosticSeverity, "severity")
			if severity is not None
			else None
		)
		status_filter = (
			_validate_enum(status, EventLifecycleStatus, "lifecycle status")
			if status is not None
			else None
		)
		if source_id is not None:
			source_id = _validate_pattern(source_id, _IDENTIFIER_PATTERN, "source_id")
		if diagnostic_code is not None:
			diagnostic_code = _validate_pattern(
				diagnostic_code,
				_DIAGNOSTIC_CODE_PATTERN,
				"diagnostic_code",
			)

		conditions: list[str] = []
		parameters: list[object] = []
		if severity_filter is not None:
			conditions.append("severity = ?")
			parameters.append(severity_filter.value)
		if source_id is not None:
			conditions.append("source_id = ?")
			parameters.append(source_id)
		if diagnostic_code is not None:
			conditions.append("diagnostic_code = ?")
			parameters.append(diagnostic_code)
		if status_filter is not None:
			conditions.append(
				"""
				(SELECT new_status
				 FROM diagnostic_event_lifecycle
				 WHERE event_id = diagnostic_events.event_id
				 ORDER BY transition_id DESC LIMIT 1) = ?
				"""
			)
			parameters.append(status_filter.value)

		where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
		direction = "DESC" if newest_first else "ASC"
		parameters.extend((limit, offset))
		with self._database.connection() as connection:
			rows = connection.execute(
				f"""
				SELECT event_id FROM diagnostic_events
				{where_clause}
				ORDER BY created_at {direction}, event_id {direction}
				LIMIT ? OFFSET ?
				""",
				parameters,
			).fetchall()
			events = [
				_event_from_connection(connection, row["event_id"])
				for row in rows
			]
		if any(event is None for event in events):
			raise sqlite3.DatabaseError("A listed diagnostic event disappeared during retrieval.")
		return [event for event in events if event is not None]


class DiagnosticEventStore:
	"""Append-only event store with explicit, transactional lifecycle changes."""

	def __init__(self, database_path: str | Path):
		self._database = VehicleHistoryDatabase(database_path)
		self._reader = DiagnosticEventReader(self._database)

	def read_only(self) -> DiagnosticEventReader:
		"""Return a facade exposing queries only, with no lifecycle mutations."""
		return self._reader

	def record_event(self, event: DiagnosticEventInput) -> DiagnosticEvent:
		if not isinstance(event, DiagnosticEventInput):
			raise TypeError("A validated DiagnosticEventInput is required.")
		event_id = str(uuid.uuid4())
		with self._database.connection() as connection:
			connection.execute("BEGIN IMMEDIATE")
			connection.execute(
				"""
				INSERT INTO diagnostic_events (
					event_id, event_type, severity, diagnostic_code, title,
					description, source_id, created_at, related_measurement_id,
					measurement_value_json, measurement_unit, metadata_json
				) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
				""",
				(
					event_id,
					event.event_type,
					event.severity.value,
					event.diagnostic_code,
					event.title,
					event.description,
					event.source_id,
					_format_timestamp(event.created_at),
					event.related_measurement_id,
					_json_measurement_value(event.measurement_value),
					event.measurement_unit.value if event.measurement_unit else None,
					_serialize_metadata(event.metadata),
				),
			)
			connection.execute(
				"""
				INSERT INTO diagnostic_event_lifecycle (
					event_id, previous_status, new_status, changed_at
				) VALUES (?, NULL, ?, ?)
				""",
				(
					event_id,
					EventLifecycleStatus.ACTIVE.value,
					_format_timestamp(event.created_at),
				),
			)
			created = _event_from_connection(connection, event_id)
			if created is None:
				raise sqlite3.DatabaseError("Inserted diagnostic event could not be read.")
		return created

	def acknowledge_event(
		self,
		event_id: str,
		*,
		at: datetime | None = None,
	) -> DiagnosticEvent:
		return self._transition(event_id, EventLifecycleStatus.ACKNOWLEDGED, at)

	def resolve_event(
		self,
		event_id: str,
		*,
		at: datetime | None = None,
	) -> DiagnosticEvent:
		return self._transition(event_id, EventLifecycleStatus.RESOLVED, at)

	def get_event(self, event_id: str) -> DiagnosticEvent | None:
		return self._reader.get_event(event_id)

	def get_lifecycle_history(
		self,
		event_id: str,
	) -> tuple[DiagnosticEventLifecycleEntry, ...]:
		return self._reader.get_lifecycle_history(event_id)

	def list_events(
		self,
		limit: int = 100,
		offset: int = 0,
		*,
		severity: DiagnosticSeverity | str | None = None,
		source_id: str | None = None,
		diagnostic_code: str | None = None,
		status: EventLifecycleStatus | str | None = None,
		newest_first: bool = True,
	) -> list[DiagnosticEvent]:
		return self._reader.list_events(
			limit,
			offset,
			severity=severity,
			source_id=source_id,
			diagnostic_code=diagnostic_code,
			status=status,
			newest_first=newest_first,
		)

	def _transition(
		self,
		event_id: str,
		new_status: EventLifecycleStatus,
		at: datetime | None,
	) -> DiagnosticEvent:
		event_id = _validate_event_id(event_id)
		changed_at = _normalize_timestamp(at if at is not None else datetime.now(timezone.utc))
		with self._database.connection() as connection:
			connection.execute("BEGIN IMMEDIATE")
			event_row = connection.execute(
				"SELECT created_at FROM diagnostic_events WHERE event_id = ?",
				(event_id,),
			).fetchone()
			if event_row is None:
				raise EventNotFoundError(f"Diagnostic event {event_id} does not exist.")
			latest = connection.execute(
				"""
				SELECT previous_status, new_status, changed_at
				FROM diagnostic_event_lifecycle
				WHERE event_id = ?
				ORDER BY transition_id DESC
				LIMIT 1
				""",
				(event_id,),
			).fetchone()
			if latest is None:
				raise sqlite3.DatabaseError(
					f"Diagnostic event {event_id} has no lifecycle history."
				)
			previous_status = _validate_enum(
				latest["new_status"],
				EventLifecycleStatus,
				"stored lifecycle status",
			)
			previous_changed_at = _parse_timestamp(latest["changed_at"])
			if changed_at < previous_changed_at:
				raise InvalidLifecycleTransitionError(
					"Lifecycle timestamps cannot precede the previous event state."
				)
			try:
				transition = DiagnosticEventLifecycleEntry(
					previous_status,
					new_status,
					changed_at,
				)
			except ValueError as error:
				raise InvalidLifecycleTransitionError(str(error)) from error
			connection.execute(
				"""
				INSERT INTO diagnostic_event_lifecycle (
					event_id, previous_status, new_status, changed_at
				) VALUES (?, ?, ?, ?)
				""",
				(
					event_id,
					previous_status.value,
					transition.status.value,
					_format_timestamp(transition.changed_at),
				),
			)
			updated = _event_from_connection(connection, event_id)
			if updated is None:
				raise sqlite3.DatabaseError("Updated diagnostic event could not be read.")
		return updated


def _event_from_connection(
	connection: sqlite3.Connection,
	event_id: str,
) -> DiagnosticEvent | None:
	row = connection.execute(
		"SELECT * FROM diagnostic_events WHERE event_id = ?",
		(event_id,),
	).fetchone()
	if row is None:
		return None
	history = _lifecycle_from_connection(connection, event_id)
	try:
		metadata = json.loads(row["metadata_json"])
		measurement_value = (
			json.loads(row["measurement_value_json"])
			if row["measurement_value_json"] is not None
			else None
		)
		event = DiagnosticEventInput(
			event_type=row["event_type"],
			severity=row["severity"],
			diagnostic_code=row["diagnostic_code"],
			title=row["title"],
			description=row["description"],
			source_id=row["source_id"],
			created_at=_parse_timestamp(row["created_at"]),
			related_measurement_id=row["related_measurement_id"],
			measurement_value=measurement_value,
			measurement_unit=row["measurement_unit"],
			metadata=metadata,
		)
		return DiagnosticEvent(
			event_id=row["event_id"],
			event_type=event.event_type,
			severity=event.severity,
			diagnostic_code=event.diagnostic_code,
			title=event.title,
			description=event.description,
			source_id=event.source_id,
			created_at=event.created_at,
			related_measurement_id=event.related_measurement_id,
			measurement_value=event.measurement_value,
			measurement_unit=event.measurement_unit,
			metadata=event.metadata,
			lifecycle_history=history,
		)
	except (TypeError, ValueError, json.JSONDecodeError) as error:
		raise sqlite3.DatabaseError(
			f"Stored diagnostic event {event_id} is malformed."
		) from error


def _lifecycle_from_connection(
	connection: sqlite3.Connection,
	event_id: str,
) -> tuple[DiagnosticEventLifecycleEntry, ...]:
	rows = connection.execute(
		"""
		SELECT previous_status, new_status, changed_at
		FROM diagnostic_event_lifecycle
		WHERE event_id = ?
		ORDER BY transition_id
		""",
		(event_id,),
	).fetchall()
	try:
		return tuple(
			DiagnosticEventLifecycleEntry(
				row["previous_status"],
				row["new_status"],
				_parse_timestamp(row["changed_at"]),
			)
			for row in rows
		)
	except (TypeError, ValueError) as error:
		raise sqlite3.DatabaseError(
			f"Lifecycle history for diagnostic event {event_id} is malformed."
		) from error


def _validate_page(limit: int, offset: int, newest_first: bool) -> None:
	if type(limit) is not int or not 1 <= limit <= 500:
		raise ValueError("Event limit must be an integer between 1 and 500.")
	if type(offset) is not int or offset < 0:
		raise ValueError("Event offset must be a non-negative integer.")
	if type(newest_first) is not bool:
		raise TypeError("Newest-first ordering must be a boolean.")


def _format_timestamp(value: datetime) -> str:
	return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _parse_timestamp(value: object) -> datetime:
	if not isinstance(value, str):
		raise ValueError("Stored timestamps must be ISO-8601 text.")
	try:
		return _normalize_timestamp(datetime.fromisoformat(value))
	except ValueError as error:
		raise ValueError("Stored timestamp is not a valid timezone-aware ISO-8601 value.") from error


def _json_measurement_value(value: object) -> str | None:
	if value is None:
		return None
	try:
		return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
	except (TypeError, ValueError) as error:
		raise ValueError("Measurement value could not be encoded as JSON.") from error


def _validate_event_id(value: str) -> str:
	if not isinstance(value, str):
		raise ValueError("event_id must be a UUID string.")
	try:
		return str(uuid.UUID(value))
	except ValueError as error:
		raise ValueError("event_id must be a UUID string.") from error
