import json
import sqlite3
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Protocol

from .database import VehicleHistoryDatabase
from .models import MaintenanceRecord, MaintenanceRecordInput


class ConfirmationRequiredError(PermissionError):
	"""Raised when a destructive operation lacks explicit confirmation."""


class RecordNotFoundError(LookupError):
	"""Raised when an update or deletion targets no maintenance record."""


class HumanDeletionConfirmer(Protocol):
	def confirm_deletion(self, record: MaintenanceRecord) -> bool:
		"""Ask a human to confirm deletion of the displayed record."""


class MaintenanceStore:
	source = "sqlite"

	def __init__(self, database_path: str | Path):
		self._database = VehicleHistoryDatabase(database_path)

	def create_record(self, record: MaintenanceRecordInput) -> MaintenanceRecord:
		validated = validate_record(record)
		now = _utc_now()
		with self._database.connection() as connection:
			cursor = connection.execute(
				"""
				INSERT INTO vehicle_history (
					entry_type, service_date, mileage, maintenance_type,
					description, parts_used_json, notes, created_at, updated_at
				) VALUES ('maintenance', ?, ?, ?, ?, ?, ?, ?, ?)
				""",
				(
					validated.service_date,
					validated.mileage,
					validated.maintenance_type,
					validated.description,
					json.dumps(list(validated.parts_used), ensure_ascii=False),
					validated.notes,
					now,
					now,
				),
			)
			record_id = cursor.lastrowid
			row = connection.execute(
				"SELECT * FROM vehicle_history WHERE entry_type = 'maintenance' AND record_id = ?",
				(record_id,),
			).fetchone()
			if row is None:
				raise sqlite3.DatabaseError("Inserted maintenance record could not be read.")
			created = _record_from_row(row)
		return created

	def get_record(self, record_id: int) -> MaintenanceRecord | None:
		_validate_record_id(record_id)
		with self._database.connection() as connection:
			row = connection.execute(
				"SELECT * FROM vehicle_history WHERE entry_type = 'maintenance' AND record_id = ?",
				(record_id,),
			).fetchone()
		return _record_from_row(row) if row is not None else None

	def list_records(
		self,
		limit: int = 100,
		offset: int = 0,
		*,
		newest_first: bool = True,
	) -> list[MaintenanceRecord]:
		if type(limit) is not int or not 1 <= limit <= 500:
			raise ValueError("Record limit must be an integer between 1 and 500.")
		if type(offset) is not int or offset < 0:
			raise ValueError("Record offset must be a non-negative integer.")
		if type(newest_first) is not bool:
			raise TypeError("Newest-first ordering must be a boolean.")
		with self._database.connection() as connection:
			rows = connection.execute(
				"""
				SELECT * FROM vehicle_history
				WHERE entry_type = 'maintenance'
				""",
			).fetchall()
		records = [_record_from_row(row) for row in rows]
		records.sort(
			key=lambda record: _record_sort_key(record.service_date, record.record_id),
			reverse=newest_first,
		)
		return records[offset : offset + limit]

	def get_last_record(self) -> MaintenanceRecord | None:
		records = self.list_records(limit=1, newest_first=True)
		return records[0] if records else None

	def update_record(self, record_id: int, record: MaintenanceRecordInput) -> MaintenanceRecord:
		_validate_record_id(record_id)
		validated = validate_record(record)
		now = _utc_now()
		with self._database.connection() as connection:
			connection.execute("BEGIN IMMEDIATE")
			current_row = connection.execute(
				"SELECT * FROM vehicle_history WHERE entry_type = 'maintenance' AND record_id = ?",
				(record_id,),
			).fetchone()
			if current_row is None:
				raise RecordNotFoundError(f"Maintenance record {record_id} does not exist.")
			service_date = (
				current_row["service_date"]
				if record.service_date == current_row["service_date"]
				else validated.service_date
			)
			cursor = connection.execute(
				"""
				UPDATE vehicle_history
				SET service_date = ?, mileage = ?, maintenance_type = ?,
					description = ?, parts_used_json = ?, notes = ?, updated_at = ?
				WHERE entry_type = 'maintenance' AND record_id = ?
				""",
				(
					service_date,
					validated.mileage,
					validated.maintenance_type,
					validated.description,
					json.dumps(list(validated.parts_used), ensure_ascii=False),
					validated.notes,
					now,
					record_id,
				),
			)
			if cursor.rowcount != 1:
				raise RecordNotFoundError(f"Maintenance record {record_id} does not exist.")
			row = connection.execute(
				"SELECT * FROM vehicle_history WHERE entry_type = 'maintenance' AND record_id = ?",
				(record_id,),
			).fetchone()
			if row is None:
				raise RecordNotFoundError(f"Maintenance record {record_id} disappeared during update.")
			updated = _record_from_row(row)
		return updated

	def delete_record(
		self,
		record_id: int,
		*,
		confirmer: HumanDeletionConfirmer | None = None,
	) -> None:
		_validate_record_id(record_id)
		if confirmer is None or not callable(getattr(confirmer, "confirm_deletion", None)):
			raise ConfirmationRequiredError(
				"An interactive human-confirmation provider is required to delete a record."
			)
		record = self.get_record(record_id)
		if record is None:
			raise RecordNotFoundError(f"Maintenance record {record_id} does not exist.")
		if confirmer.confirm_deletion(record) is not True:
			raise ConfirmationRequiredError("The human did not confirm record deletion.")
		with self._database.connection() as connection:
			connection.execute("BEGIN IMMEDIATE")
			current_row = connection.execute(
				"SELECT * FROM vehicle_history WHERE entry_type = 'maintenance' AND record_id = ?",
				(record_id,),
			).fetchone()
			if current_row is None:
				raise RecordNotFoundError(f"Maintenance record {record_id} does not exist.")
			if _record_from_row(current_row) != record:
				raise ConfirmationRequiredError(
					"The record changed after confirmation; review it and confirm again."
				)
			cursor = connection.execute(
				"DELETE FROM vehicle_history WHERE entry_type = 'maintenance' AND record_id = ?",
				(record_id,),
			)
			if cursor.rowcount != 1:
				raise RecordNotFoundError(f"Maintenance record {record_id} does not exist.")

def validate_record(record: MaintenanceRecordInput) -> MaintenanceRecordInput:
	if not isinstance(record, MaintenanceRecordInput):
		raise TypeError("A MaintenanceRecordInput is required.")
	if not isinstance(record.service_date, str):
		raise TypeError("Service date must be an ISO-8601 date or date-time string.")
	try:
		parsed_day = date.fromisoformat(record.service_date)
	except ValueError:
		parsed_day = None
	if parsed_day is not None and parsed_day.isoformat() == record.service_date:
		service_date = record.service_date
	else:
		service_date = _normalize_timestamp(record.service_date)
	if record.mileage is not None and (type(record.mileage) is not int or record.mileage < 0):
		raise ValueError("Mileage must be absent or a non-negative integer.")

	maintenance_type = _required_text(record.maintenance_type, "Maintenance type", 100)
	description = _required_text(record.description, "Description", 2000)
	if not isinstance(record.parts_used, (list, tuple)):
		raise TypeError("Parts used must be a list or tuple of strings.")
	if len(record.parts_used) > 50:
		raise ValueError("At most 50 parts may be recorded.")
	parts_used = tuple(
		_required_text(part, "Part name", 200) for part in record.parts_used
	)
	notes = _optional_text(record.notes, "Notes", 5000)
	return MaintenanceRecordInput(
		service_date,
		record.mileage,
		maintenance_type,
		description,
		parts_used,
		notes,
	)


def _required_text(value: str, label: str, maximum_length: int) -> str:
	if not isinstance(value, str):
		raise TypeError(f"{label} must be text.")
	normalized = value.strip()
	if not normalized:
		raise ValueError(f"{label} cannot be empty.")
	if len(normalized) > maximum_length:
		raise ValueError(f"{label} cannot exceed {maximum_length} characters.")
	return normalized


def _optional_text(value: str, label: str, maximum_length: int) -> str:
	if not isinstance(value, str):
		raise TypeError(f"{label} must be text.")
	normalized = value.strip()
	if len(normalized) > maximum_length:
		raise ValueError(f"{label} cannot exceed {maximum_length} characters.")
	return normalized


def _validate_record_id(record_id: int) -> None:
	if type(record_id) is not int or record_id <= 0:
		raise ValueError("Record ID must be a positive integer.")


def _normalize_timestamp(value: str) -> str:
	try:
		parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
	except ValueError as error:
		raise ValueError("Service date must be an ISO-8601 date or date-time.") from error
	if parsed.tzinfo is None or parsed.utcoffset() is None:
		raise ValueError("Service date-time must include a timezone.")
	return parsed.astimezone(timezone.utc).isoformat()


def _record_sort_key(service_date: str, record_id: int) -> tuple[datetime, int]:
	try:
		parsed_day = date.fromisoformat(service_date)
	except ValueError:
		parsed_day = None
	if parsed_day is not None and parsed_day.isoformat() == service_date:
		instant = datetime.combine(parsed_day, time.min, tzinfo=timezone.utc)
	else:
		try:
			parsed = datetime.fromisoformat(service_date.replace("Z", "+00:00"))
		except ValueError as error:
			raise ValueError(f"Maintenance record {record_id} has an invalid service date.") from error
		if parsed.tzinfo is None or parsed.utcoffset() is None:
			raise ValueError(
				f"Maintenance record {record_id} has a date-time without a timezone."
			)
		instant = parsed.astimezone(timezone.utc)
	return instant, record_id


def _record_from_row(row: sqlite3.Row) -> MaintenanceRecord:
	parts = json.loads(row["parts_used_json"])
	if not isinstance(parts, list) or not all(isinstance(part, str) for part in parts):
		raise ValueError(f"Maintenance record {row['record_id']} has invalid stored parts data.")
	return MaintenanceRecord(
		record_id=row["record_id"],
		service_date=row["service_date"],
		mileage=row["mileage"],
		maintenance_type=row["maintenance_type"],
		description=row["description"],
		parts_used=tuple(parts),
		notes=row["notes"],
		created_at=row["created_at"],
		updated_at=row["updated_at"],
	)


def _utc_now() -> str:
	return datetime.now(timezone.utc).isoformat()
