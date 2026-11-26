import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from diagnostic_history import (
	DiagnosticEventInput,
	DiagnosticEventStore,
	DiagnosticSeverity,
	EventLifecycleStatus,
	EventNotFoundError,
	InvalidLifecycleTransitionError,
)
from telemetry_quality import TelemetryUnit


UTC = timezone.utc
CREATED = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)


def _event(
	code="ENG_TEMP_HIGH",
	*,
	event_type="vehicle_warning",
	severity=DiagnosticSeverity.WARNING,
	title="Engine temperature warning",
	description="The diagnostic source reported high engine temperature.",
	source_id="esp32.engine",
	created_at=CREATED,
	related_measurement_id="engine_temperature_c",
	measurement_value=105.5,
	measurement_unit=TelemetryUnit.CELSIUS,
	metadata=None,
):
	return DiagnosticEventInput(
		event_type=event_type,
		severity=severity,
		diagnostic_code=code,
		title=title,
		description=description,
		source_id=source_id,
		created_at=created_at,
		related_measurement_id=related_measurement_id,
		measurement_value=measurement_value,
		measurement_unit=measurement_unit,
		metadata={} if metadata is None else metadata,
	)


class DiagnosticEventModelTests(unittest.TestCase):
	def test_valid_event_model_and_timezone_normalization(self):
		event = _event(
			created_at=datetime(
				2026,
				10,
				31,
				14,
				0,
				tzinfo=timezone(timedelta(hours=2)),
			)
		)

		self.assertEqual(event.created_at, CREATED)
		self.assertEqual(event.severity, DiagnosticSeverity.WARNING)
		self.assertEqual(event.measurement_unit, TelemetryUnit.CELSIUS)
		self.assertEqual(event.measurement_value, 105.5)

	def test_all_severity_levels_are_supported(self):
		for severity in DiagnosticSeverity:
			with self.subTest(severity=severity):
				self.assertEqual(_event(severity=severity).severity, severity)

	def test_event_fields_and_measurement_value_are_validated(self):
		invalid_events = (
			{"event_type": "bad type"},
			{"code": "lowercase_code"},
			{"source_id": "bad source"},
			{"title": ""},
			{"description": "x" * 4001},
			{"created_at": datetime(2026, 10, 31, 12, 0)},
			{"measurement_unit": None},
			{"measurement_value": float("nan")},
			{"measurement_value": True, "measurement_unit": TelemetryUnit.RPM},
			{"measurement_value": "105", "measurement_unit": TelemetryUnit.CELSIUS},
		)
		for overrides in invalid_events:
			with self.subTest(overrides=overrides):
				with self.assertRaises((TypeError, ValueError)):
					_event(**overrides)

	def test_metadata_validation_and_immutability_are_explicit(self):
		metadata = {"bus": {"address": 3}, "flags": [1, "warning"]}
		event = _event(metadata=metadata)
		metadata["bus"]["address"] = 4

		self.assertEqual(event.metadata["bus"]["address"], 3)
		self.assertEqual(event.metadata["flags"], (1, "warning"))
		with self.assertRaises(TypeError):
			event.metadata["bus"]["address"] = 5
		with self.assertRaises(TypeError):
			event.metadata["flags"][0] = 2
		for bad_metadata in (
			{"number": float("inf")},
			{"nested": {1: "not a string key"}},
			{"unsupported": object()},
		):
			with self.subTest(metadata=bad_metadata):
				with self.assertRaises(ValueError):
					_event(metadata=bad_metadata)


class DiagnosticEventStoreTests(unittest.TestCase):
	def setUp(self):
		self._temporary_directory = tempfile.TemporaryDirectory()
		self.database_path = Path(self._temporary_directory.name) / "vehicle.sqlite3"
		self.store = DiagnosticEventStore(self.database_path)

	def tearDown(self):
		self._temporary_directory.cleanup()

	def test_record_event_starts_active_and_round_trips_fields(self):
		recorded = self.store.record_event(_event(metadata={"source_sequence": 7}))

		self.assertEqual(recorded.status, EventLifecycleStatus.ACTIVE)
		self.assertEqual(recorded.diagnostic_code, "ENG_TEMP_HIGH")
		self.assertEqual(recorded.created_at, CREATED)
		self.assertIsNone(recorded.acknowledged_at)
		self.assertIsNone(recorded.resolved_at)
		self.assertEqual(len(recorded.event_id), 36)
		self.assertEqual(recorded.lifecycle_history[0].status, EventLifecycleStatus.ACTIVE)
		self.assertEqual(recorded.metadata["source_sequence"], 7)
		self.assertEqual(recorded.measurement_value, 105.5)

	def test_all_severities_persist_and_filter(self):
		for severity in DiagnosticSeverity:
			self.store.record_event(_event(code="CODE_" + severity.value, severity=severity))

		for severity in DiagnosticSeverity:
			with self.subTest(severity=severity):
				results = self.store.list_events(severity=severity)
				self.assertEqual(len(results), 1)
				self.assertEqual(results[0].severity, severity)

	def test_acknowledgement_is_not_resolution_and_history_is_append_only(self):
		created = self.store.record_event(_event())
		acknowledged = self.store.acknowledge_event(
			created.event_id,
			at=CREATED + timedelta(minutes=1),
		)

		self.assertEqual(acknowledged.status, EventLifecycleStatus.ACKNOWLEDGED)
		self.assertEqual(acknowledged.acknowledged_at, CREATED + timedelta(minutes=1))
		self.assertIsNone(acknowledged.resolved_at)
		self.assertEqual(len(acknowledged.lifecycle_history), 2)

		resolved = self.store.resolve_event(
			created.event_id,
			at=CREATED + timedelta(minutes=3),
		)
		self.assertEqual(resolved.status, EventLifecycleStatus.RESOLVED)
		self.assertEqual(resolved.acknowledged_at, CREATED + timedelta(minutes=1))
		self.assertEqual(resolved.resolved_at, CREATED + timedelta(minutes=3))
		self.assertEqual(
			[entry.status for entry in resolved.lifecycle_history],
			[
				EventLifecycleStatus.ACTIVE,
				EventLifecycleStatus.ACKNOWLEDGED,
				EventLifecycleStatus.RESOLVED,
			],
		)

	def test_active_event_can_be_resolved_without_acknowledgement(self):
		event = self.store.record_event(_event())
		resolved = self.store.resolve_event(event.event_id, at=CREATED + timedelta(seconds=5))

		self.assertEqual(resolved.status, EventLifecycleStatus.RESOLVED)
		self.assertIsNone(resolved.acknowledged_at)
		self.assertIsNotNone(resolved.resolved_at)

	def test_invalid_transitions_leave_existing_history_unchanged(self):
		event = self.store.record_event(_event())
		self.store.acknowledge_event(event.event_id, at=CREATED + timedelta(minutes=1))
		with self.assertRaises(InvalidLifecycleTransitionError):
			self.store.acknowledge_event(event.event_id, at=CREATED + timedelta(minutes=2))
		self.assertEqual(
			len(self.store.get_lifecycle_history(event.event_id)),
			2,
		)

		resolved = self.store.resolve_event(event.event_id, at=CREATED + timedelta(minutes=3))
		with self.assertRaises(InvalidLifecycleTransitionError):
			self.store.acknowledge_event(event.event_id, at=CREATED + timedelta(minutes=4))
		with self.assertRaises(InvalidLifecycleTransitionError):
			self.store.resolve_event(event.event_id, at=CREATED + timedelta(minutes=4))
		with self.assertRaises(InvalidLifecycleTransitionError):
			self.store.resolve_event(event.event_id, at=CREATED + timedelta(minutes=2))
		self.assertEqual(self.store.get_event(event.event_id), resolved)

	def test_repeated_diagnostic_codes_create_distinct_events(self):
		first = self.store.record_event(_event())
		second = self.store.record_event(_event(created_at=CREATED + timedelta(seconds=1)))

		self.assertNotEqual(first.event_id, second.event_id)
		self.assertEqual(
			len(self.store.list_events(diagnostic_code="ENG_TEMP_HIGH")),
			2,
		)

	def test_events_are_ordered_by_instant_across_timezone_offsets(self):
		first = self.store.record_event(
			_event(
				code="EVENT_FIRST",
				created_at=datetime(
					2026,
					10,
					31,
					14,
					0,
					tzinfo=timezone(timedelta(hours=2)),
				),
			)
		)
		second = self.store.record_event(
			_event(
				code="EVENT_SECOND",
				created_at=datetime(2026, 10, 31, 12, 30, tzinfo=UTC),
			)
		)

		self.assertEqual(
			[event.event_id for event in self.store.list_events()],
			[second.event_id, first.event_id],
		)
		self.assertEqual(first.created_at.tzinfo, UTC)

	def test_filters_and_pagination(self):
		active = self.store.record_event(
			_event(code="TEMP_HIGH", source_id="esp32.engine", created_at=CREATED)
		)
		acknowledged = self.store.record_event(
			_event(
				code="TEMP_HIGH",
				source_id="esp32.body",
				severity=DiagnosticSeverity.ERROR,
				created_at=CREATED + timedelta(minutes=1),
			)
		)
		self.store.acknowledge_event(
			acknowledged.event_id,
			at=CREATED + timedelta(minutes=2),
		)
		self.store.record_event(
			_event(
				code="VOLT_LOW",
				source_id="esp32.body",
				severity=DiagnosticSeverity.CRITICAL,
				created_at=CREATED + timedelta(minutes=3),
			)
		)

		filtered = self.store.list_events(
			severity=DiagnosticSeverity.ERROR,
			source_id="esp32.body",
			diagnostic_code="TEMP_HIGH",
			status=EventLifecycleStatus.ACKNOWLEDGED,
		)
		self.assertEqual([event.event_id for event in filtered], [acknowledged.event_id])
		self.assertEqual(
			[event.event_id for event in self.store.list_events(limit=1)],
			[self.store.list_events()[0].event_id],
		)
		self.assertEqual(
			[event.event_id for event in self.store.list_events(offset=1, limit=1)],
			[self.store.list_events()[1].event_id],
		)
		self.assertEqual(
			[event.event_id for event in self.store.list_events(newest_first=False)],
			[active.event_id, acknowledged.event_id, self.store.list_events()[0].event_id],
		)

	def test_query_validation_and_missing_event_errors(self):
		with self.assertRaises(ValueError):
			self.store.list_events(limit=0)
		with self.assertRaises(ValueError):
			self.store.list_events(offset=-1)
		with self.assertRaises(ValueError):
			self.store.list_events(severity="emergency")
		with self.assertRaises(EventNotFoundError):
			self.store.acknowledge_event("00000000-0000-0000-0000-000000000001")
		with self.assertRaises(ValueError):
			self.store.get_event("not-a-uuid")

	def test_read_only_reader_exposes_no_lifecycle_mutations(self):
		event = self.store.record_event(_event())
		reader = self.store.read_only()

		self.assertEqual(reader.get_event(event.event_id), event)
		self.assertEqual(reader.list_events()[0], event)
		self.assertFalse(hasattr(reader, "acknowledge_event"))
		self.assertFalse(hasattr(reader, "resolve_event"))
		self.assertFalse(hasattr(reader, "delete_event"))

	def test_database_failure_rolls_back_event_creation(self):
		with closing(sqlite3.connect(self.database_path)) as connection, connection:
			connection.execute(
				"""
				CREATE TRIGGER test_fail_lifecycle_insert
				BEFORE INSERT ON diagnostic_event_lifecycle
				WHEN NEW.new_status = 'active'
				BEGIN
					SELECT RAISE(ABORT, 'injected test failure');
				END
				"""
			)

		with self.assertRaises(sqlite3.IntegrityError):
			self.store.record_event(_event())
		self.assertEqual(self.store.read_only().list_events(), [])
		with closing(sqlite3.connect(self.database_path)) as connection, connection:
			count = connection.execute(
				"SELECT COUNT(*) FROM diagnostic_events"
			).fetchone()[0]
		self.assertEqual(count, 0)

	def test_database_failure_does_not_partially_acknowledge(self):
		event = self.store.record_event(_event())
		with closing(sqlite3.connect(self.database_path)) as connection, connection:
			connection.execute(
				"""
				CREATE TRIGGER test_fail_ack_insert
				BEFORE INSERT ON diagnostic_event_lifecycle
				WHEN NEW.new_status = 'acknowledged'
				BEGIN
					SELECT RAISE(ABORT, 'injected test failure');
				END
				"""
			)

		with self.assertRaises(sqlite3.IntegrityError):
			self.store.acknowledge_event(event.event_id, at=CREATED + timedelta(minutes=1))
		current = self.store.get_event(event.event_id)
		self.assertEqual(current.status, EventLifecycleStatus.ACTIVE)
		self.assertEqual(len(current.lifecycle_history), 1)

	def test_reinitialization_preserves_events_and_schema_is_idempotent(self):
		event = self.store.record_event(_event())
		self.store.acknowledge_event(event.event_id, at=CREATED + timedelta(minutes=1))

		reopened = DiagnosticEventStore(self.database_path)
		persisted = reopened.get_event(event.event_id)
		self.assertEqual(persisted.status, EventLifecycleStatus.ACKNOWLEDGED)
		self.assertEqual(len(persisted.lifecycle_history), 2)
		with closing(sqlite3.connect(self.database_path)) as connection, connection:
			version = connection.execute(
				"""
				SELECT version FROM extension_schema_version
				WHERE component = 'diagnostic_history'
				"""
			).fetchone()[0]
		self.assertEqual(version, 1)

	def test_diagnostic_events_do_not_create_maintenance_or_odometer_records(self):
		self.store.record_event(_event())
		with closing(sqlite3.connect(self.database_path)) as connection, connection:
			maintenance_count = connection.execute(
				"SELECT COUNT(*) FROM vehicle_history"
			).fetchone()[0]
			odometer_count = connection.execute(
				"SELECT COUNT(*) FROM odometer_readings"
			).fetchone()[0]
			event_count = connection.execute(
				"SELECT COUNT(*) FROM diagnostic_events"
			).fetchone()[0]

		self.assertEqual(maintenance_count, 0)
		self.assertEqual(odometer_count, 0)
		self.assertEqual(event_count, 1)

	def test_database_triggers_preserve_event_and_lifecycle_records(self):
		event = self.store.record_event(_event())
		with closing(sqlite3.connect(self.database_path)) as connection, connection:
			with self.assertRaises(sqlite3.IntegrityError):
				connection.execute(
					"UPDATE diagnostic_events SET title = 'overwritten' WHERE event_id = ?",
					(event.event_id,),
				)
			with self.assertRaises(sqlite3.IntegrityError):
				connection.execute(
					"DELETE FROM diagnostic_event_lifecycle WHERE event_id = ?",
					(event.event_id,),
				)
			with self.assertRaises(sqlite3.IntegrityError):
				connection.execute(
					"DELETE FROM diagnostic_events WHERE event_id = ?",
					(event.event_id,),
				)
		self.assertEqual(self.store.get_event(event.event_id).title, event.title)


if __name__ == "__main__":
	unittest.main()
