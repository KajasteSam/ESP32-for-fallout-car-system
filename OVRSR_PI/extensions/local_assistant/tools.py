import copy
import math
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from typing import Callable, Mapping

from .contracts import (
	DataSnapshot,
	MaintenanceHistoryProvider,
	ResponseProvenance,
	TelemetryProvider,
)


_NO_ARGUMENTS_SCHEMA: dict[str, object] = {
	"type": "object",
	"properties": {},
	"required": [],
	"additionalProperties": False,
}

_SENSOR_FIELDS: dict[str, dict[str, object]] = {
	"engine_state": {"type": "string", "maxLength": 40},
	"rpm": {"type": "number", "minimum": 0, "maximum": 20000},
	"engine_temperature_c": {"type": "number", "minimum": -50, "maximum": 250},
	"coolant_temperature_c": {"type": "number", "minimum": -50, "maximum": 200},
	"oil_temperature_c": {"type": "number", "minimum": -50, "maximum": 300},
	"battery_voltage_v": {"type": "number", "minimum": 0, "maximum": 100},
	"speed_kmh": {"type": "number", "minimum": 0, "maximum": 500},
}

_SENSOR_DATA_SCHEMA: dict[str, object] = {
	"type": "object",
	"properties": _SENSOR_FIELDS,
	"minProperties": 1,
	"additionalProperties": False,
}

_DIAGNOSTIC_EVENT_SCHEMA: dict[str, object] = {
	"type": "object",
	"properties": {
		"code": {"type": "string", "minLength": 1, "maxLength": 64},
		"message": {"type": "string", "minLength": 1, "maxLength": 1000},
		"severity": {
			"type": "string",
			"enum": ["critical", "high", "medium", "low", "info", "unknown"],
		},
		"occurred_at": {"type": "string", "format": "date-time"},
	},
	"required": ["code", "message", "severity", "occurred_at"],
	"additionalProperties": False,
}

_DIAGNOSTICS_DATA_SCHEMA: dict[str, object] = {
	"type": "object",
	"properties": {
		"events": {
			"type": "array",
			"maxItems": 100,
			"items": _DIAGNOSTIC_EVENT_SCHEMA,
		},
	},
	"required": ["events"],
	"additionalProperties": False,
}

_MAINTENANCE_RECORD_SCHEMA: dict[str, object] = {
	"type": "object",
	"properties": {
		"record_id": {"type": "integer", "minimum": 1},
		"service_date": {
			"oneOf": [
				{"type": "string", "format": "date-time"},
				{"type": "string", "format": "date"},
			]
		},
		"mileage": {"type": ["integer", "null"], "minimum": 0},
		"maintenance_type": {"type": "string", "minLength": 1, "maxLength": 100},
		"description": {"type": "string", "minLength": 1, "maxLength": 2000},
		"parts_used": {
			"type": "array",
			"maxItems": 50,
			"items": {"type": "string", "minLength": 1, "maxLength": 200},
		},
		"notes": {"type": "string", "maxLength": 5000},
		"created_at": {"type": "string", "format": "date-time"},
		"updated_at": {"type": "string", "format": "date-time"},
	},
	"required": [
		"record_id",
		"service_date",
		"mileage",
		"maintenance_type",
		"description",
		"parts_used",
		"notes",
		"created_at",
		"updated_at",
	],
	"additionalProperties": False,
}


def _output_schema(data_schema: Mapping[str, object]) -> dict[str, object]:
	return {
		"type": "object",
		"properties": {
			"status": {
				"type": "string",
				"enum": ["available", "stale", "unavailable", "invalid"],
			},
			"provenance": {
				"type": "string",
				"enum": [
					"sensor_data",
					"maintenance_database",
					"general_llm",
					"unverified",
				],
			},
			"source": {"type": "string"},
			"observed_at": {"type": ["string", "null"], "format": "date-time"},
			"data": copy.deepcopy(data_schema),
			"message": {"type": ["string", "null"]},
		},
		"required": ["status", "provenance", "source", "observed_at", "data", "message"],
		"additionalProperties": False,
	}


_TOOL_SCHEMAS = {
	"get_current_telemetry": _output_schema(_SENSOR_DATA_SCHEMA),
	"get_recent_diagnostics": _output_schema(_DIAGNOSTICS_DATA_SCHEMA),
	"get_maintenance_history": _output_schema(
		{
			"type": "array",
			"maxItems": 500,
			"items": _MAINTENANCE_RECORD_SCHEMA,
		}
	),
	"get_last_maintenance_record": _output_schema(
		{"oneOf": [_MAINTENANCE_RECORD_SCHEMA, {"type": "null"}]}
	),
}


@dataclass(frozen=True)
class ToolDefinition:
	name: str
	description: str
	input_schema: Mapping[str, object]
	output_schema: Mapping[str, object]


class ReadOnlyToolset:
	"""Allowlisted read-only application tools; no database or hardware access is exposed."""

	_TOOL_NAMES = (
		"get_current_telemetry",
		"get_recent_diagnostics",
		"get_maintenance_history",
		"get_last_maintenance_record",
	)

	def __init__(
		self,
		telemetry: TelemetryProvider | None = None,
		maintenance: MaintenanceHistoryProvider | None = None,
		*,
		max_telemetry_age_seconds: int = 30,
		history_limit: int = 500,
		clock: Callable[[], datetime] | None = None,
	):
		if type(max_telemetry_age_seconds) is not int or max_telemetry_age_seconds < 0:
			raise ValueError("Maximum telemetry age must be a non-negative integer.")
		if type(history_limit) is not int or not 1 <= history_limit <= 500:
			raise ValueError("History limit must be an integer between 1 and 500.")
		self._telemetry = telemetry
		self._maintenance = maintenance
		self._max_age = max_telemetry_age_seconds
		self._history_limit = history_limit
		self._clock = clock or (lambda: datetime.now(timezone.utc))
		self._handlers: dict[str, Callable[[], dict[str, object]]] = {
			"get_current_telemetry": self.get_current_telemetry,
			"get_recent_diagnostics": self.get_recent_diagnostics,
			"get_maintenance_history": self.get_maintenance_history,
			"get_last_maintenance_record": self.get_last_maintenance_record,
		}

	@property
	def definitions(self) -> tuple[ToolDefinition, ...]:
		descriptions = {
			"get_current_telemetry": "Read the latest measured vehicle telemetry.",
			"get_recent_diagnostics": "Read recent diagnostic data from the vehicle data provider.",
			"get_maintenance_history": "Read locally persisted maintenance records in chronological order.",
			"get_last_maintenance_record": "Read the most recent locally persisted maintenance record.",
		}
		return tuple(
			ToolDefinition(
				name,
				descriptions[name],
				copy.deepcopy(_NO_ARGUMENTS_SCHEMA),
				copy.deepcopy(_TOOL_SCHEMAS[name]),
			)
			for name in self._TOOL_NAMES
		)

	def invoke(self, name: str, arguments: Mapping[str, object] | None = None) -> dict[str, object]:
		if not isinstance(name, str) or name not in self._handlers:
			raise PermissionError(f"Tool is not allowlisted: {name}")
		if arguments is None:
			arguments = {}
		if not isinstance(arguments, Mapping) or arguments:
			raise ValueError(f"{name} accepts no arguments.")
		return self._handlers[name]()

	def get_current_telemetry(self) -> dict[str, object]:
		if self._telemetry is None:
			return _unavailable("sensor_provider", "No sensor provider is configured.")
		try:
			snapshot = self._telemetry.get_current_telemetry()
		except (OSError, TimeoutError):
			return _unavailable("sensor_provider", "The sensor provider could not be reached.")
		return self._snapshot_result(snapshot, "sensor_data", _validate_sensor_data)

	def get_recent_diagnostics(self) -> dict[str, object]:
		if self._telemetry is None:
			return _unavailable("diagnostics_provider", "No diagnostics provider is configured.")
		try:
			snapshot = self._telemetry.get_recent_diagnostics()
		except (OSError, TimeoutError):
			return _unavailable("diagnostics_provider", "The diagnostics provider could not be reached.")
		return self._snapshot_result(snapshot, "sensor_data", _validate_diagnostics_data)

	def get_maintenance_history(self) -> dict[str, object]:
		if self._maintenance is None:
			return _unavailable("maintenance_store", "No maintenance history provider is configured.")
		try:
			source = _maintenance_source(self._maintenance.source)
			records = self._maintenance.list_records(
				self._history_limit,
				newest_first=True,
			)
			if not isinstance(records, (list, tuple)) or len(records) > self._history_limit:
				raise ValueError("Maintenance provider returned an invalid record collection.")
			data = [
				_validate_maintenance_record(record.to_dict())
				for record in records
			]
			order = [
				_maintenance_sort_key(record["service_date"], record["record_id"])
				for record in data
			]
			if order != sorted(order, reverse=True):
				raise ValueError("Maintenance provider returned records out of newest-first order.")
			data.reverse()
		except (AttributeError, TypeError, ValueError):
			return _invalid(
				"maintenance_store",
				"Maintenance history is invalid and cannot be verified.",
			)
		except (OSError, TimeoutError):
			return _unavailable("maintenance_store", "The maintenance database could not be read.")
		return _result("available", "maintenance_database", source, data)

	def get_last_maintenance_record(self) -> dict[str, object]:
		if self._maintenance is None:
			return _unavailable("maintenance_store", "No maintenance history provider is configured.")
		try:
			source = _maintenance_source(self._maintenance.source)
			record = self._maintenance.get_last_record()
			data = _validate_maintenance_record(record.to_dict()) if record is not None else None
		except (AttributeError, TypeError, ValueError):
			return _invalid(
				"maintenance_store",
				"Maintenance history is invalid and cannot be verified.",
			)
		except (OSError, TimeoutError):
			return _unavailable("maintenance_store", "The maintenance database could not be read.")
		if data is None:
			return _unavailable(
				source,
				"No maintenance records are stored.",
				"maintenance_database",
			)
		return _result("available", "maintenance_database", source, data)

	def _snapshot_result(
		self,
		snapshot: DataSnapshot,
		provenance: ResponseProvenance,
		validate_data: Callable[[object], dict[str, object]],
	) -> dict[str, object]:
		if not isinstance(snapshot, DataSnapshot):
			return _invalid("sensor_provider", "Provider returned an invalid snapshot.")
		if not isinstance(snapshot.source, str) or not snapshot.source.strip():
			return _invalid("sensor_provider", "Provider source is missing.")
		if type(snapshot.simulated) is not bool:
			return _invalid(snapshot.source, "Provider simulation marker is invalid.")
		if snapshot.message is not None and (
			not isinstance(snapshot.message, str) or len(snapshot.message) > 1000
		):
			return _invalid(snapshot.source, "Provider status message is invalid.")
		if snapshot.observed_at is not None:
			try:
				_validate_timestamp(snapshot.observed_at)
			except (TypeError, ValueError, OverflowError):
				return _invalid(snapshot.source, "Provider timestamp is invalid.")
		if snapshot.simulated:
			return _unavailable(
				snapshot.source,
				"Simulated data cannot verify live vehicle state.",
				"unverified",
				observed_at=snapshot.observed_at,
			)
		if snapshot.status == "unavailable":
			return _unavailable(
				snapshot.source,
				snapshot.message or "The provider has no measured data.",
				provenance,
				observed_at=snapshot.observed_at,
			)
		if snapshot.status not in ("available", "stale"):
			return _invalid(snapshot.source, "Provider returned an invalid data status.")
		try:
			observed_at = _validate_timestamp(snapshot.observed_at)
			data = validate_data(snapshot.data)
		except (TypeError, ValueError, OverflowError):
			return _invalid(
				snapshot.source,
				"Provider data or its timestamp is invalid and cannot be verified.",
				observed_at=snapshot.observed_at if isinstance(snapshot.observed_at, str) else None,
			)

		now = self._clock()
		if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
			return _invalid(snapshot.source, "Tool clock returned an invalid timestamp.")
		age_seconds = (now - observed_at).total_seconds()
		if snapshot.status == "stale" or age_seconds < 0 or age_seconds > self._max_age:
			return _result(
				"stale",
				provenance,
				snapshot.source,
				observed_at=snapshot.observed_at,
				message="The measured data is stale and cannot verify the current vehicle state.",
			)
		return _result(
			"available",
			provenance,
			snapshot.source,
			data,
			observed_at=snapshot.observed_at,
		)


def _validate_sensor_data(value: object) -> dict[str, object]:
	if not isinstance(value, Mapping) or not value:
		raise ValueError("Sensor data must be a non-empty object.")
	if set(value) - set(_SENSOR_FIELDS):
		raise ValueError("Sensor data contains an unsupported field.")
	result: dict[str, object] = {}
	for field, measurement in value.items():
		if field == "engine_state":
			if not isinstance(measurement, str) or not measurement.strip() or len(measurement) > 40:
				raise ValueError("Engine state must be non-empty text of at most 40 characters.")
		else:
			if isinstance(measurement, bool) or not isinstance(measurement, (int, float)):
				raise ValueError(f"Sensor field {field} must be numeric.")
			if not math.isfinite(measurement):
				raise ValueError(f"Sensor field {field} must be finite.")
			minimum = _SENSOR_FIELDS[field]["minimum"]
			maximum = _SENSOR_FIELDS[field]["maximum"]
			if not minimum <= measurement <= maximum:
				raise ValueError(f"Sensor field {field} is outside its accepted range.")
		result[field] = measurement
	return result


def _validate_diagnostics_data(value: object) -> dict[str, object]:
	if not isinstance(value, Mapping) or set(value) != {"events"}:
		raise ValueError("Diagnostics data must contain only an events list.")
	events = value["events"]
	if not isinstance(events, (list, tuple)) or len(events) > 100:
		raise ValueError("Diagnostics events must be a list of at most 100 items.")
	validated_events = []
	for event in events:
		if not isinstance(event, Mapping) or set(event) != {
			"code",
			"message",
			"severity",
			"occurred_at",
		}:
			raise ValueError("Diagnostic event fields are invalid.")
		code, message, severity = event["code"], event["message"], event["severity"]
		if not isinstance(code, str) or not code.strip() or len(code) > 64:
			raise ValueError("Diagnostic code is invalid.")
		if not isinstance(message, str) or not message.strip() or len(message) > 1000:
			raise ValueError("Diagnostic message is invalid.")
		if severity not in ("critical", "high", "medium", "low", "info", "unknown"):
			raise ValueError("Diagnostic severity is invalid.")
		_validate_timestamp(event["occurred_at"])
		validated_events.append(dict(event))
	return {"events": validated_events}


def _validate_maintenance_record(value: object) -> dict[str, object]:
	if not isinstance(value, Mapping):
		raise ValueError("Maintenance record must be an object.")
	required = {
		"record_id",
		"service_date",
		"mileage",
		"maintenance_type",
		"description",
		"parts_used",
		"notes",
		"created_at",
		"updated_at",
	}
	if set(value) != required:
		raise ValueError("Maintenance record fields do not match the record schema.")
	record_id, mileage = value["record_id"], value["mileage"]
	if type(record_id) is not int or record_id < 1:
		raise ValueError("Maintenance record ID must be a positive integer.")
	if mileage is not None and (type(mileage) is not int or mileage < 0):
		raise ValueError("Maintenance mileage must be absent or a non-negative integer.")
	service_date = value["service_date"]
	if not isinstance(service_date, str):
		raise ValueError("Maintenance service date must be text.")
	try:
		if date.fromisoformat(service_date).isoformat() != service_date:
			raise ValueError("Maintenance service date must use ISO-8601 format.")
	except ValueError:
		try:
			parsed_service_date = datetime.fromisoformat(service_date.replace("Z", "+00:00"))
		except ValueError as error:
			raise ValueError("Maintenance service date must use ISO-8601 format.") from error
		if parsed_service_date.tzinfo is None or parsed_service_date.utcoffset() is None:
			raise ValueError("Maintenance service date-time must include a timezone.")
	for field, maximum in (("maintenance_type", 100), ("description", 2000)):
		text = value[field]
		if not isinstance(text, str) or not text.strip() or len(text) > maximum:
			raise ValueError(f"Maintenance {field} is invalid.")
	parts = value["parts_used"]
	if not isinstance(parts, (list, tuple)) or len(parts) > 50:
		raise ValueError("Maintenance parts list is invalid.")
	if any(not isinstance(part, str) or not part.strip() or len(part) > 200 for part in parts):
		raise ValueError("Maintenance parts contain invalid values.")
	notes = value["notes"]
	if not isinstance(notes, str) or len(notes) > 5000:
		raise ValueError("Maintenance notes are invalid.")
	_validate_timestamp(value["created_at"])
	_validate_timestamp(value["updated_at"])
	return {
		"record_id": record_id,
		"service_date": service_date,
		"mileage": mileage,
		"maintenance_type": value["maintenance_type"],
		"description": value["description"],
		"parts_used": list(parts),
		"notes": notes,
		"created_at": value["created_at"],
		"updated_at": value["updated_at"],
	}


def _maintenance_sort_key(service_date: str, record_id: int) -> tuple[datetime, int]:
	try:
		parsed_day = date.fromisoformat(service_date)
	except ValueError:
		parsed_day = None
	if parsed_day is not None and parsed_day.isoformat() == service_date:
		instant = datetime.combine(parsed_day, time.min, tzinfo=timezone.utc)
	else:
		instant = _validate_timestamp(service_date)
	return instant, record_id


def _maintenance_source(value: object) -> str:
	if not isinstance(value, str) or not value.strip() or len(value) > 100:
		raise ValueError("Maintenance provider source is invalid.")
	return value


def _validate_timestamp(value: object) -> datetime:
	if not isinstance(value, str):
		raise ValueError("Timestamp must be an ISO-8601 string.")
	parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
	if parsed.tzinfo is None or parsed.utcoffset() is None:
		raise ValueError("Timestamp must include a timezone.")
	return parsed.astimezone(timezone.utc)


def _result(
	status: str,
	provenance: ResponseProvenance,
	source: str,
	data: object = None,
	*,
	observed_at: str | None = None,
	message: str | None = None,
) -> dict[str, object]:
	return {
		"status": status,
		"provenance": provenance,
		"source": source,
		"observed_at": observed_at,
		"data": data,
		"message": message,
	}


def _unavailable(
	source: str,
	message: str,
	provenance: ResponseProvenance = "unverified",
	*,
	observed_at: str | None = None,
) -> dict[str, object]:
	return _result(
		"unavailable",
		provenance,
		source,
		observed_at=observed_at,
		message=message,
	)


def _invalid(
	source: str,
	message: str,
	*,
	observed_at: str | None = None,
) -> dict[str, object]:
	return _result(
		"invalid",
		"unverified",
		source,
		observed_at=observed_at,
		message=message,
	)
