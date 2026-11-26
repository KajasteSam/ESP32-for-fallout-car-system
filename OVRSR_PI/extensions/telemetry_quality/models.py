"""Immutable telemetry values with explicit provenance and quality."""

import math
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from types import MappingProxyType


DEFAULT_MAX_AGE = timedelta(seconds=30)
_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_MAX_DIAGNOSTIC_LENGTH = 1000
_MAX_STATE_LENGTH = 256

TelemetryValue = int | float | bool | str


class TelemetryStatus(str, Enum):
	"""Quality state for one measurement."""

	VALID = "valid"
	STALE = "stale"
	UNAVAILABLE = "unavailable"
	INVALID = "invalid"
	SIMULATED = "simulated"


class TelemetryUnit(str, Enum):
	"""Units supported by the standalone model."""

	UNITLESS = "1"
	STATE = "state"
	BOOLEAN = "bool"
	RPM = "rpm"
	CELSIUS = "°C"
	VOLT = "V"
	KILOMETERS_PER_HOUR = "km/h"
	KILOMETER = "km"
	PERCENT = "%"
	KILOPASCAL = "kPa"


@dataclass(frozen=True, init=False)
class TelemetryMeasurement:
	"""One immutable typed measurement with an evaluated freshness status.

	Use the constructor for a supplied value. Missing and rejected values should
	be represented with the ``unavailable`` and ``invalid`` class methods.
	"""

	measurement_id: str
	value: TelemetryValue | None
	unit: TelemetryUnit
	source_id: str
	timestamp: datetime | None
	status: TelemetryStatus
	diagnostic: str | None
	simulated: bool

	def __init__(
		self,
		measurement_id: str,
		value: TelemetryValue,
		unit: TelemetryUnit | str,
		source_id: str,
		timestamp: datetime,
		*,
		max_age: timedelta = DEFAULT_MAX_AGE,
		now: datetime | None = None,
		simulated: bool,
		diagnostic: str | None = None,
	):
		measurement_id = _validate_identifier(measurement_id, "measurement_id")
		source_id = _validate_identifier(source_id, "source_id")
		unit = _validate_unit(unit)
		_validate_value(value, unit)
		_validate_timestamp(timestamp, "timestamp")
		_validate_max_age(max_age)
		current_time = now if now is not None else datetime.now(timezone.utc)
		_validate_timestamp(current_time, "now")
		if type(simulated) is not bool:
			raise ValueError("simulated must be a boolean.")
		diagnostic = _validate_diagnostic(diagnostic)

		if timestamp > current_time:
			status = TelemetryStatus.INVALID
			value = None
			diagnostic = "Measurement timestamp is in the future."
		elif simulated:
			status = TelemetryStatus.SIMULATED
		elif current_time - timestamp > max_age:
			status = TelemetryStatus.STALE
			diagnostic = diagnostic or "Measurement exceeds the configured maximum age."
		else:
			status = TelemetryStatus.VALID

		object.__setattr__(self, "measurement_id", measurement_id)
		object.__setattr__(self, "value", value)
		object.__setattr__(self, "unit", unit)
		object.__setattr__(self, "source_id", source_id)
		object.__setattr__(self, "timestamp", timestamp)
		object.__setattr__(self, "status", status)
		object.__setattr__(self, "diagnostic", diagnostic)
		object.__setattr__(self, "simulated", simulated)

	@classmethod
	def unavailable(
		cls,
		measurement_id: str,
		unit: TelemetryUnit | str,
		source_id: str,
		diagnostic: str = "Measurement is unavailable.",
	) -> "TelemetryMeasurement":
		"""Create an explicit missing measurement without inventing a value."""
		return cls._without_value(
			measurement_id,
			unit,
			source_id,
			TelemetryStatus.UNAVAILABLE,
			diagnostic,
			timestamp=None,
		)

	@classmethod
	def invalid(
		cls,
		measurement_id: str,
		unit: TelemetryUnit | str,
		source_id: str,
		diagnostic: str,
		*,
		timestamp: datetime | None = None,
		simulated: bool = False,
	) -> "TelemetryMeasurement":
		"""Record a rejected measurement without retaining its invalid value."""
		if type(simulated) is not bool:
			raise ValueError("simulated must be a boolean.")
		measurement = cls._without_value(
			measurement_id,
			unit,
			source_id,
			TelemetryStatus.INVALID,
			diagnostic,
			timestamp=timestamp,
		)
		object.__setattr__(measurement, "simulated", simulated)
		return measurement

	@property
	def is_verified_real(self) -> bool:
		"""Whether this value is fresh, validated, and not marked simulated."""
		return self.status is TelemetryStatus.VALID and not self.simulated

	@classmethod
	def _without_value(
		cls,
		measurement_id: str,
		unit: TelemetryUnit | str,
		source_id: str,
		status: TelemetryStatus,
		diagnostic: str,
		*,
		timestamp: datetime | None,
	) -> "TelemetryMeasurement":
		measurement_id = _validate_identifier(measurement_id, "measurement_id")
		source_id = _validate_identifier(source_id, "source_id")
		unit = _validate_unit(unit)
		diagnostic = _validate_diagnostic(diagnostic, required=True)
		if timestamp is not None:
			_validate_timestamp(timestamp, "timestamp")
		measurement = object.__new__(cls)
		object.__setattr__(measurement, "measurement_id", measurement_id)
		object.__setattr__(measurement, "value", None)
		object.__setattr__(measurement, "unit", unit)
		object.__setattr__(measurement, "source_id", source_id)
		object.__setattr__(measurement, "timestamp", timestamp)
		object.__setattr__(measurement, "status", status)
		object.__setattr__(measurement, "diagnostic", diagnostic)
		object.__setattr__(measurement, "simulated", False)
		return measurement


@dataclass(frozen=True, init=False)
class TelemetrySnapshot(Mapping[str, TelemetryMeasurement]):
	"""Read-only collection that makes every expected measurement explicit."""

	source_id: str
	_expected_units: Mapping[str, TelemetryUnit]
	_measurements: Mapping[str, TelemetryMeasurement]

	def __init__(
		self,
		source_id: str,
		expected_units: Mapping[str, TelemetryUnit | str],
		measurements: Iterable[TelemetryMeasurement] = (),
	):
		source_id = _validate_identifier(source_id, "source_id")
		if not isinstance(expected_units, Mapping):
			raise ValueError("expected_units must be a mapping of measurement IDs to units.")
		normalized_units: dict[str, TelemetryUnit] = {}
		for measurement_id, unit in expected_units.items():
			measurement_id = _validate_identifier(measurement_id, "measurement_id")
			if measurement_id in normalized_units:
				raise ValueError(f"Duplicate expected measurement: {measurement_id}.")
			normalized_units[measurement_id] = _validate_unit(unit)

		provided: dict[str, TelemetryMeasurement] = {}
		for measurement in measurements:
			if not isinstance(measurement, TelemetryMeasurement):
				raise ValueError("measurements must contain TelemetryMeasurement values.")
			if measurement.measurement_id not in normalized_units:
				raise ValueError(
					f"Unexpected measurement in snapshot: {measurement.measurement_id}."
				)
			if measurement.measurement_id in provided:
				raise ValueError(
					f"Duplicate measurement in snapshot: {measurement.measurement_id}."
				)
			if measurement.unit is not normalized_units[measurement.measurement_id]:
				raise ValueError(
					f"Unit mismatch for measurement {measurement.measurement_id}."
				)
			provided[measurement.measurement_id] = measurement

		resolved: dict[str, TelemetryMeasurement] = {}
		for measurement_id, unit in normalized_units.items():
			if measurement_id in provided:
				resolved[measurement_id] = provided[measurement_id]
			else:
				resolved[measurement_id] = TelemetryMeasurement.unavailable(
					measurement_id,
					unit,
					source_id,
					"Measurement was not included in this snapshot.",
				)

		object.__setattr__(self, "source_id", source_id)
		object.__setattr__(self, "_expected_units", MappingProxyType(normalized_units))
		object.__setattr__(self, "_measurements", MappingProxyType(resolved))

	@property
	def expected_units(self) -> Mapping[str, TelemetryUnit]:
		return self._expected_units

	@property
	def measurements(self) -> Mapping[str, TelemetryMeasurement]:
		return self._measurements

	def get_measurement(self, measurement_id: str) -> TelemetryMeasurement:
		"""Return a measurement or raise ``KeyError`` for an undeclared ID."""
		return self._measurements[measurement_id]

	def __getitem__(self, measurement_id: str) -> TelemetryMeasurement:
		return self.get_measurement(measurement_id)

	def __iter__(self) -> Iterator[str]:
		return iter(self._measurements)

	def __len__(self) -> int:
		return len(self._measurements)


def _validate_identifier(value: object, label: str) -> str:
	if not isinstance(value, str) or not _IDENTIFIER_PATTERN.fullmatch(value):
		raise ValueError(
			f"{label} must be 1-128 characters using letters, digits, dot, underscore, colon, or hyphen."
		)
	return value


def _validate_unit(value: object) -> TelemetryUnit:
	try:
		return TelemetryUnit(value)
	except (TypeError, ValueError) as error:
		allowed = ", ".join(unit.value for unit in TelemetryUnit)
		raise ValueError(f"Unsupported telemetry unit {value!r}; supported units: {allowed}.") from error


def _validate_value(value: object, unit: TelemetryUnit) -> None:
	if value is None:
		raise ValueError("A valid telemetry measurement must include a value.")
	if unit is TelemetryUnit.BOOLEAN:
		if type(value) is not bool:
			raise ValueError("The bool unit requires a boolean value.")
		return
	if unit is TelemetryUnit.STATE:
		if not isinstance(value, str) or not value.strip() or len(value) > _MAX_STATE_LENGTH:
			raise ValueError(
				f"The state unit requires non-empty text of at most {_MAX_STATE_LENGTH} characters."
			)
		return
	if type(value) not in (int, float):
		raise ValueError(f"Unit {unit.value!r} requires a numeric value.")
	if isinstance(value, float) and not math.isfinite(value):
		raise ValueError("Telemetry values must be finite.")


def _validate_timestamp(value: object, label: str) -> None:
	if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
		raise ValueError(f"{label} must be a timezone-aware datetime.")


def _validate_max_age(value: object) -> None:
	if not isinstance(value, timedelta) or value <= timedelta(0):
		raise ValueError("max_age must be a positive timedelta.")


def _validate_diagnostic(value: object, *, required: bool = False) -> str | None:
	if value is None and not required:
		return None
	if not isinstance(value, str) or not value.strip() or len(value) > _MAX_DIAGNOSTIC_LENGTH:
		raise ValueError(
			f"diagnostic must be non-empty text of at most {_MAX_DIAGNOSTIC_LENGTH} characters."
		)
	return value.strip()
