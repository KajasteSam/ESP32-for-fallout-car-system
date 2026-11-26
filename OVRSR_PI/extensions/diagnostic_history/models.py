"""Immutable diagnostic event and lifecycle records."""

import json
import math
import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from types import MappingProxyType
from typing import TypeVar

try:
	from telemetry_quality import TelemetryUnit
except ModuleNotFoundError as error:
	if error.name != "telemetry_quality":
		raise
	from ..telemetry_quality import TelemetryUnit


_EVENT_TYPE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_DIAGNOSTIC_CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_.-]{0,63}$")
_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_MAX_METADATA_BYTES = 16_384
_MAX_METADATA_DEPTH = 8
_MAX_METADATA_ITEMS = 128

DiagnosticMeasurementValue = int | float | bool | str
EnumT = TypeVar("EnumT", bound=Enum)


class DiagnosticSeverity(str, Enum):
	INFO = "INFO"
	WARNING = "WARNING"
	ERROR = "ERROR"
	CRITICAL = "CRITICAL"


class EventLifecycleStatus(str, Enum):
	ACTIVE = "active"
	ACKNOWLEDGED = "acknowledged"
	RESOLVED = "resolved"


@dataclass(frozen=True)
class DiagnosticEventInput:
	"""Validated event occurrence supplied by a trusted diagnostic source."""

	event_type: str
	severity: DiagnosticSeverity | str
	diagnostic_code: str
	title: str
	description: str
	source_id: str
	created_at: datetime
	related_measurement_id: str | None = None
	measurement_value: DiagnosticMeasurementValue | None = None
	measurement_unit: TelemetryUnit | str | None = None
	metadata: Mapping[str, object] = field(default_factory=dict)

	def __post_init__(self) -> None:
		object.__setattr__(
			self,
			"event_type",
			_validate_pattern(self.event_type, _EVENT_TYPE_PATTERN, "event_type"),
		)
		object.__setattr__(
			self,
			"severity",
			_validate_enum(self.severity, DiagnosticSeverity, "severity"),
		)
		object.__setattr__(
			self,
			"diagnostic_code",
			_validate_pattern(
				self.diagnostic_code,
				_DIAGNOSTIC_CODE_PATTERN,
				"diagnostic_code",
			),
		)
		object.__setattr__(self, "title", _validate_text(self.title, "title", 160))
		object.__setattr__(
			self,
			"description",
			_validate_text(self.description, "description", 4000),
		)
		object.__setattr__(
			self,
			"source_id",
			_validate_pattern(self.source_id, _IDENTIFIER_PATTERN, "source_id"),
		)
		object.__setattr__(self, "created_at", _normalize_timestamp(self.created_at))
		if self.related_measurement_id is not None:
			object.__setattr__(
				self,
				"related_measurement_id",
				_validate_pattern(
					self.related_measurement_id,
					_IDENTIFIER_PATTERN,
					"related_measurement_id",
				),
			)

		if (self.measurement_value is None) != (self.measurement_unit is None):
			raise ValueError("measurement_value and measurement_unit must be provided together.")
		if self.measurement_unit is not None:
			unit = _validate_enum(self.measurement_unit, TelemetryUnit, "measurement_unit")
			_validate_measurement_value(self.measurement_value, unit)
			object.__setattr__(self, "measurement_unit", unit)
		metadata = _freeze_metadata(self.metadata)
		_serialize_metadata(metadata)
		object.__setattr__(self, "metadata", metadata)


@dataclass(frozen=True)
class DiagnosticEventLifecycleEntry:
	"""One append-only lifecycle transition."""

	previous_status: EventLifecycleStatus | str | None
	status: EventLifecycleStatus | str
	changed_at: datetime

	def __post_init__(self) -> None:
		status = _validate_enum(self.status, EventLifecycleStatus, "lifecycle status")
		previous_status = (
			_validate_enum(self.previous_status, EventLifecycleStatus, "previous lifecycle status")
			if self.previous_status is not None
			else None
		)
		if previous_status is None:
			if status is not EventLifecycleStatus.ACTIVE:
				raise ValueError("A lifecycle history must begin in the active state.")
		elif (previous_status, status) not in (
			(EventLifecycleStatus.ACTIVE, EventLifecycleStatus.ACKNOWLEDGED),
			(EventLifecycleStatus.ACTIVE, EventLifecycleStatus.RESOLVED),
			(EventLifecycleStatus.ACKNOWLEDGED, EventLifecycleStatus.RESOLVED),
		):
			raise ValueError(
				f"Lifecycle transition {previous_status.value} -> {status.value} is not allowed."
			)
		object.__setattr__(self, "previous_status", previous_status)
		object.__setattr__(self, "status", status)
		object.__setattr__(self, "changed_at", _normalize_timestamp(self.changed_at))


@dataclass(frozen=True)
class DiagnosticEvent:
	"""Immutable event details with current lifecycle derived from its history."""

	event_id: str
	event_type: str
	severity: DiagnosticSeverity
	diagnostic_code: str
	title: str
	description: str
	source_id: str
	created_at: datetime
	related_measurement_id: str | None
	measurement_value: DiagnosticMeasurementValue | None
	measurement_unit: TelemetryUnit | None
	metadata: Mapping[str, object]
	lifecycle_history: tuple[DiagnosticEventLifecycleEntry, ...]

	def __post_init__(self) -> None:
		event_id = _validate_event_id(self.event_id)
		event_input = DiagnosticEventInput(
			self.event_type,
			self.severity,
			self.diagnostic_code,
			self.title,
			self.description,
			self.source_id,
			self.created_at,
			self.related_measurement_id,
			self.measurement_value,
			self.measurement_unit,
			self.metadata,
		)
		history = tuple(self.lifecycle_history)
		if not history or not all(
			isinstance(entry, DiagnosticEventLifecycleEntry) for entry in history
		):
			raise ValueError("A diagnostic event must have lifecycle history entries.")
		first = history[0]
		if (
			first.previous_status is not None
			or first.status is not EventLifecycleStatus.ACTIVE
			or first.changed_at != event_input.created_at
		):
			raise ValueError("Lifecycle history must begin active at the event creation time.")
		for previous, current in zip(history, history[1:]):
			if (
				current.previous_status is not previous.status
				or current.changed_at < previous.changed_at
			):
				raise ValueError("Lifecycle history is inconsistent or out of chronological order.")

		object.__setattr__(self, "event_id", event_id)
		for field_name in (
			"event_type",
			"severity",
			"diagnostic_code",
			"title",
			"description",
			"source_id",
			"created_at",
			"related_measurement_id",
			"measurement_value",
			"measurement_unit",
			"metadata",
		):
			object.__setattr__(self, field_name, getattr(event_input, field_name))
		object.__setattr__(self, "lifecycle_history", history)

	@property
	def status(self) -> EventLifecycleStatus:
		return self.lifecycle_history[-1].status

	@property
	def acknowledged_at(self) -> datetime | None:
		for entry in self.lifecycle_history:
			if entry.status is EventLifecycleStatus.ACKNOWLEDGED:
				return entry.changed_at
		return None

	@property
	def resolved_at(self) -> datetime | None:
		for entry in self.lifecycle_history:
			if entry.status is EventLifecycleStatus.RESOLVED:
				return entry.changed_at
		return None


def _validate_measurement_value(
	value: object,
	unit: TelemetryUnit,
) -> None:
	if value is None:
		raise ValueError("A supplied measurement value cannot be empty.")
	if unit is TelemetryUnit.BOOLEAN:
		if type(value) is not bool:
			raise ValueError("The bool unit requires a boolean measurement value.")
		return
	if unit is TelemetryUnit.STATE:
		if not isinstance(value, str) or not value.strip() or len(value) > 256:
			raise ValueError("The state unit requires non-empty text of at most 256 characters.")
		return
	if type(value) not in (int, float):
		raise ValueError(f"Unit {unit.value!r} requires a numeric measurement value.")
	if isinstance(value, float) and not math.isfinite(value):
		raise ValueError("Measurement values must be finite.")


def _freeze_metadata(value: object, depth: int = 0) -> Mapping[str, object]:
	if not isinstance(value, Mapping):
		raise ValueError("metadata must be a mapping with JSON-compatible values.")
	frozen = _freeze_json_value(value, depth)
	if not isinstance(frozen, Mapping):
		raise ValueError("metadata must be a mapping with JSON-compatible values.")
	return frozen


def _freeze_json_value(value: object, depth: int) -> object:
	if depth > _MAX_METADATA_DEPTH:
		raise ValueError(f"metadata nesting cannot exceed {_MAX_METADATA_DEPTH} levels.")
	if value is None or type(value) in (bool, int):
		return value
	if isinstance(value, float):
		if not math.isfinite(value):
			raise ValueError("metadata numbers must be finite.")
		return value
	if isinstance(value, str):
		if len(value) > _MAX_METADATA_BYTES:
			raise ValueError("metadata text value exceeds the size limit.")
		return value
	if isinstance(value, Mapping):
		if len(value) > _MAX_METADATA_ITEMS:
			raise ValueError(f"metadata objects may contain at most {_MAX_METADATA_ITEMS} items.")
		frozen: dict[str, object] = {}
		for key, item in value.items():
			if not isinstance(key, str) or not key or len(key) > 128:
				raise ValueError("metadata object keys must be non-empty text of at most 128 characters.")
			frozen[key] = _freeze_json_value(item, depth + 1)
		return MappingProxyType(frozen)
	if isinstance(value, (list, tuple)):
		if len(value) > _MAX_METADATA_ITEMS:
			raise ValueError(f"metadata arrays may contain at most {_MAX_METADATA_ITEMS} items.")
		return tuple(_freeze_json_value(item, depth + 1) for item in value)
	raise ValueError("metadata values must be JSON-compatible primitives, objects, or arrays.")


def _serialize_metadata(metadata: Mapping[str, object]) -> str:
	try:
		serialized = json.dumps(
			_thaw_json_value(metadata),
			ensure_ascii=False,
			allow_nan=False,
			separators=(",", ":"),
		)
		size = len(serialized.encode("utf-8"))
	except (TypeError, ValueError, UnicodeEncodeError) as error:
		raise ValueError("metadata could not be encoded as valid JSON.") from error
	if size > _MAX_METADATA_BYTES:
		raise ValueError(f"metadata cannot exceed {_MAX_METADATA_BYTES} UTF-8 bytes.")
	return serialized


def _thaw_json_value(value: object) -> object:
	if isinstance(value, Mapping):
		return {key: _thaw_json_value(item) for key, item in value.items()}
	if isinstance(value, tuple):
		return [_thaw_json_value(item) for item in value]
	return value


def _validate_pattern(value: object, pattern: re.Pattern[str], label: str) -> str:
	if not isinstance(value, str) or not pattern.fullmatch(value):
		raise ValueError(f"{label} has an invalid format.")
	return value


def _validate_text(value: object, label: str, max_length: int) -> str:
	if not isinstance(value, str) or not value.strip() or len(value) > max_length:
		raise ValueError(f"{label} must be non-empty text of at most {max_length} characters.")
	if "\0" in value:
		raise ValueError(f"{label} cannot contain a NUL character.")
	return value.strip()


def _validate_enum(value: object, enum_type: type[EnumT], label: str) -> EnumT:
	try:
		return enum_type(value)
	except (TypeError, ValueError) as error:
		allowed = ", ".join(member.value for member in enum_type)
		raise ValueError(f"{label} must be one of: {allowed}.") from error


def _normalize_timestamp(value: object) -> datetime:
	if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
		raise ValueError("Event timestamps must be timezone-aware datetimes.")
	return value.astimezone(timezone.utc)


def _validate_event_id(value: object) -> str:
	if not isinstance(value, str):
		raise ValueError("event_id must be a UUID string.")
	try:
		return str(uuid.UUID(value))
	except (ValueError, AttributeError) as error:
		raise ValueError("event_id must be a UUID string.") from error
