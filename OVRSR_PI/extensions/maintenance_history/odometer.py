import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from .database import VehicleHistoryDatabase


OdometerSource = Literal["manual", "vehicle_telemetry"]
ODOMETER_UNIT = "km"


@dataclass(frozen=True)
class OdometerReadingInput:
	recorded_at: str
	mileage: int
	unit: str = ODOMETER_UNIT
	source: OdometerSource = "manual"
	note: str = ""


@dataclass(frozen=True)
class OdometerReading:
	reading_id: int
	recorded_at: str
	mileage: int
	unit: str
	source: OdometerSource
	note: str


@dataclass(frozen=True)
class OdometerCorrection:
	correction_id: int
	reading_id: int
	previous_mileage: int
	corrected_mileage: int
	corrected_at: str
	reason: str


class OdometerSequenceError(ValueError):
	"""Raised when a reading or correction would make chronological mileage decrease."""


class OdometerReadingNotFoundError(LookupError):
	"""Raised when a correction targets a missing odometer reading."""


class OdometerStore:
	"""Independent odometer history backed by the shared extension SQLite file."""

	def __init__(self, database_path: str | Path):
		self._database = VehicleHistoryDatabase(database_path)

	def add_reading(self, reading: OdometerReadingInput) -> OdometerReading:
		validated = validate_reading(reading)
		with self._database.connection() as connection:
			connection.execute("BEGIN IMMEDIATE")
			readings = _effective_readings(connection)
			previous, following = _neighbors(readings, validated.recorded_at)
			if previous is not None and validated.mileage < previous.mileage:
				raise OdometerSequenceError(
					f"{validated.mileage} km is below the previous accepted reading "
					f"of {previous.mileage} km."
				)
			if following is not None and validated.mileage > following.mileage:
				raise OdometerSequenceError(
					f"{validated.mileage} km would exceed a later accepted reading "
					f"of {following.mileage} km."
				)
			cursor = connection.execute(
				"""
				INSERT INTO odometer_readings (recorded_at, mileage, unit, source, note)
				VALUES (?, ?, ?, ?, ?)
				""",
				(
					validated.recorded_at,
					validated.mileage,
					validated.unit,
					validated.source,
					validated.note,
				),
			)
			row = _effective_reading_by_id(connection, cursor.lastrowid)
			if row is None:
				raise sqlite3.DatabaseError("Inserted odometer reading could not be read.")
			created = _reading_from_row(row)
		return created

	def list_readings(
		self,
		limit: int = 500,
		offset: int = 0,
		*,
		newest_first: bool = False,
	) -> list[OdometerReading]:
		_validate_limit(limit)
		_validate_offset(offset)
		if type(newest_first) is not bool:
			raise TypeError("Newest-first ordering must be a boolean.")
		with self._database.connection() as connection:
			readings = _effective_readings(connection)
		if newest_first:
			return list(reversed(readings))[offset : offset + limit]
		end = max(0, len(readings) - offset)
		start = max(0, end - limit)
		return readings[start:end]

	def get_latest_reading(self) -> OdometerReading | None:
		with self._database.connection() as connection:
			readings = _effective_readings(connection)
		return readings[-1] if readings else None

	def get_reading(self, reading_id: int) -> OdometerReading | None:
		_validate_reading_id(reading_id)
		with self._database.connection() as connection:
			row = _effective_reading_by_id(connection, reading_id)
		return _reading_from_row(row) if row is not None else None

	def correct_reading(
		self,
		reading_id: int,
		corrected_mileage: int,
		reason: str,
	) -> OdometerCorrection:
		_validate_reading_id(reading_id)
		_validate_mileage(corrected_mileage)
		clean_reason = _required_text(reason, "Correction reason", 1000)
		with self._database.connection() as connection:
			connection.execute("BEGIN IMMEDIATE")
			readings = _effective_readings(connection)
			index = next(
				(index for index, reading in enumerate(readings) if reading.reading_id == reading_id),
				None,
			)
			if index is None:
				raise OdometerReadingNotFoundError(
					f"Odometer reading {reading_id} does not exist."
				)
			current = readings[index]
			if corrected_mileage == current.mileage:
				raise ValueError("Corrected mileage must differ from the current reading.")
			previous = readings[index - 1] if index > 0 else None
			following = readings[index + 1] if index + 1 < len(readings) else None
			if previous is not None and corrected_mileage < previous.mileage:
				raise OdometerSequenceError(
					f"{corrected_mileage} km would be below the previous accepted reading "
					f"of {previous.mileage} km."
				)
			if following is not None and corrected_mileage > following.mileage:
				raise OdometerSequenceError(
					f"{corrected_mileage} km would exceed the next accepted reading "
					f"of {following.mileage} km."
				)
			cursor = connection.execute(
				"""
				INSERT INTO odometer_corrections (
					reading_id, previous_mileage, corrected_mileage, corrected_at, reason
				) VALUES (?, ?, ?, ?, ?)
				""",
				(
					reading_id,
					current.mileage,
					corrected_mileage,
					_utc_now(),
					clean_reason,
				),
			)
			row = connection.execute(
				"SELECT * FROM odometer_corrections WHERE correction_id = ?",
				(cursor.lastrowid,),
			).fetchone()
			if row is None:
				raise sqlite3.DatabaseError("Odometer correction could not be read.")
			correction = _correction_from_row(row)
		return correction

	def list_corrections(self, reading_id: int) -> list[OdometerCorrection]:
		_validate_reading_id(reading_id)
		with self._database.connection() as connection:
			exists = connection.execute(
				"SELECT 1 FROM odometer_readings WHERE reading_id = ?",
				(reading_id,),
			).fetchone()
			if exists is None:
				raise OdometerReadingNotFoundError(
					f"Odometer reading {reading_id} does not exist."
				)
			rows = connection.execute(
				"""
				SELECT * FROM odometer_corrections
				WHERE reading_id = ?
				ORDER BY correction_id ASC
				""",
				(reading_id,),
			).fetchall()
		return [_correction_from_row(row) for row in rows]


def validate_reading(reading: OdometerReadingInput) -> OdometerReadingInput:
	if not isinstance(reading, OdometerReadingInput):
		raise TypeError("An OdometerReadingInput is required.")
	if not isinstance(reading.recorded_at, str):
		raise TypeError("Recorded date and time must be an ISO-8601 string.")
	try:
		recorded_at = datetime.fromisoformat(reading.recorded_at.replace("Z", "+00:00"))
	except ValueError as error:
		raise ValueError("Recorded date and time must be ISO-8601 date-time.") from error
	if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
		raise ValueError("Recorded date and time must include a timezone.")
	_validate_mileage(reading.mileage)
	if reading.unit != ODOMETER_UNIT:
		raise ValueError("Odometer readings must use kilometres (km).")
	if reading.source not in ("manual", "vehicle_telemetry"):
		raise ValueError("Odometer source must be 'manual' or 'vehicle_telemetry'.")
	note = _optional_text(reading.note, "Odometer note", 2000)
	return OdometerReadingInput(
		recorded_at.astimezone(timezone.utc).isoformat(),
		reading.mileage,
		ODOMETER_UNIT,
		reading.source,
		note,
	)


def _validate_mileage(mileage: int) -> None:
	if type(mileage) is not int or mileage < 0:
		raise ValueError("Mileage must be a non-negative integer.")


def _validate_limit(limit: int) -> None:
	if type(limit) is not int or not 1 <= limit <= 5000:
		raise ValueError("Reading limit must be an integer between 1 and 5000.")


def _validate_offset(offset: int) -> None:
	if type(offset) is not int or offset < 0:
		raise ValueError("Reading offset must be a non-negative integer.")


def _validate_reading_id(reading_id: int) -> None:
	if type(reading_id) is not int or reading_id <= 0:
		raise ValueError("Reading ID must be a positive integer.")


def _neighbors(
	readings: list[OdometerReading],
	recorded_at: str,
) -> tuple[OdometerReading | None, OdometerReading | None]:
	previous = None
	for reading in readings:
		if reading.recorded_at <= recorded_at:
			previous = reading
			continue
		return previous, reading
	return previous, None


def _effective_readings(connection: sqlite3.Connection) -> list[OdometerReading]:
	rows = connection.execute(
		"""
		SELECT r.reading_id, r.recorded_at,
			COALESCE((
				SELECT c.corrected_mileage
				FROM odometer_corrections AS c
				WHERE c.reading_id = r.reading_id
				ORDER BY c.correction_id DESC
				LIMIT 1
			), r.mileage) AS mileage,
			r.unit, r.source, r.note
		FROM odometer_readings AS r
		ORDER BY r.recorded_at ASC, r.reading_id ASC
		"""
	).fetchall()
	return [_reading_from_row(row) for row in rows]


def _effective_reading_by_id(
	connection: sqlite3.Connection,
	reading_id: int,
) -> sqlite3.Row | None:
	return connection.execute(
		"""
		SELECT r.reading_id, r.recorded_at,
			COALESCE((
				SELECT c.corrected_mileage
				FROM odometer_corrections AS c
				WHERE c.reading_id = r.reading_id
				ORDER BY c.correction_id DESC
				LIMIT 1
			), r.mileage) AS mileage,
			r.unit, r.source, r.note
		FROM odometer_readings AS r
		WHERE r.reading_id = ?
		""",
		(reading_id,),
	).fetchone()


def _reading_from_row(row: sqlite3.Row) -> OdometerReading:
	return OdometerReading(
		reading_id=row["reading_id"],
		recorded_at=row["recorded_at"],
		mileage=row["mileage"],
		unit=row["unit"],
		source=row["source"],
		note=row["note"],
	)


def _correction_from_row(row: sqlite3.Row) -> OdometerCorrection:
	return OdometerCorrection(
		correction_id=row["correction_id"],
		reading_id=row["reading_id"],
		previous_mileage=row["previous_mileage"],
		corrected_mileage=row["corrected_mileage"],
		corrected_at=row["corrected_at"],
		reason=row["reason"],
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


def _utc_now() -> str:
	return datetime.now(timezone.utc).isoformat()
