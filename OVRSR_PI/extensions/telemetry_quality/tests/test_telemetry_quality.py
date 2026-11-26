import unittest
from datetime import datetime, timedelta, timezone

from telemetry_quality import (
	TelemetryMeasurement,
	TelemetrySnapshot,
	TelemetryStatus,
	TelemetryUnit,
)


NOW = datetime(2026, 10, 31, 12, 0, tzinfo=timezone.utc)


def _measurement(
	value=92.5,
	*,
	measurement_id="engine_temperature_c",
	unit=TelemetryUnit.CELSIUS,
	source_id="esp32.engine",
	timestamp=NOW,
	simulated=False,
	**kwargs,
):
	return TelemetryMeasurement(
		measurement_id,
		value,
		unit,
		source_id,
		timestamp,
		now=NOW,
		simulated=simulated,
		**kwargs,
	)


class TelemetryMeasurementTests(unittest.TestCase):
	def test_valid_real_measurement_is_verified(self):
		measurement = _measurement()

		self.assertEqual(measurement.status, TelemetryStatus.VALID)
		self.assertEqual(measurement.value, 92.5)
		self.assertEqual(measurement.unit, TelemetryUnit.CELSIUS)
		self.assertEqual(measurement.source_id, "esp32.engine")
		self.assertTrue(measurement.is_verified_real)
		self.assertFalse(measurement.simulated)

	def test_simulation_marker_must_be_explicit(self):
		with self.assertRaises(TypeError):
			TelemetryMeasurement(
				"rpm",
				1800,
				TelemetryUnit.RPM,
				"esp32.engine",
				NOW,
				now=NOW,
			)

	def test_simulated_measurement_is_never_verified_real(self):
		measurement = _measurement(simulated=True)

		self.assertEqual(measurement.status, TelemetryStatus.SIMULATED)
		self.assertEqual(measurement.value, 92.5)
		self.assertTrue(measurement.simulated)
		self.assertFalse(measurement.is_verified_real)

	def test_stale_measurement_retains_value_but_is_not_verified(self):
		measurement = _measurement(
			timestamp=NOW - timedelta(seconds=31),
			max_age=timedelta(seconds=30),
		)

		self.assertEqual(measurement.status, TelemetryStatus.STALE)
		self.assertEqual(measurement.value, 92.5)
		self.assertEqual(measurement.diagnostic, "Measurement exceeds the configured maximum age.")
		self.assertFalse(measurement.is_verified_real)

	def test_maximum_age_boundary_is_valid(self):
		measurement = _measurement(
			timestamp=NOW - timedelta(seconds=30),
			max_age=timedelta(seconds=30),
		)

		self.assertEqual(measurement.status, TelemetryStatus.VALID)

	def test_future_timestamp_is_invalid_and_value_is_discarded(self):
		measurement = _measurement(timestamp=NOW + timedelta(microseconds=1))

		self.assertEqual(measurement.status, TelemetryStatus.INVALID)
		self.assertIsNone(measurement.value)
		self.assertIn("future", measurement.diagnostic)
		self.assertFalse(measurement.is_verified_real)

	def test_timezone_offsets_are_compared_as_instants(self):
		offset_timestamp = datetime(
			2026,
			10,
			31,
			15,
			59,
			tzinfo=timezone(timedelta(hours=4)),
		)
		measurement = _measurement(
			timestamp=offset_timestamp,
			max_age=timedelta(seconds=30),
		)

		self.assertEqual(measurement.status, TelemetryStatus.STALE)
		self.assertEqual(measurement.timestamp, offset_timestamp)

	def test_missing_value_nonfinite_values_and_mismatched_types_are_rejected(self):
		invalid_values = (
			(None, TelemetryUnit.CELSIUS),
			(float("nan"), TelemetryUnit.CELSIUS),
			(float("inf"), TelemetryUnit.CELSIUS),
			(True, TelemetryUnit.RPM),
			("92.5", TelemetryUnit.CELSIUS),
			(False, TelemetryUnit.STATE),
			("", TelemetryUnit.STATE),
		)
		for value, unit in invalid_values:
			with self.subTest(value=value, unit=unit):
				with self.assertRaises(ValueError):
					_measurement(value, unit=unit)

	def test_unknown_unit_and_naive_timestamps_are_rejected(self):
		with self.assertRaisesRegex(ValueError, "Unsupported telemetry unit"):
			_measurement(unit="mph")
		with self.assertRaisesRegex(ValueError, "timezone-aware"):
			_measurement(timestamp=datetime(2026, 10, 31, 12, 0))

	def test_supported_non_numeric_values_are_explicitly_typed(self):
		state = _measurement(
			"running",
			measurement_id="engine_state",
			unit=TelemetryUnit.STATE,
		)
		switch = _measurement(
			True,
			measurement_id="ignition",
			unit=TelemetryUnit.BOOLEAN,
		)

		self.assertEqual(state.value, "running")
		self.assertEqual(switch.value, True)

	def test_unavailable_and_invalid_factories_do_not_create_values(self):
		unavailable = TelemetryMeasurement.unavailable(
			"rpm",
			TelemetryUnit.RPM,
			"esp32.engine",
		)
		invalid = TelemetryMeasurement.invalid(
			"rpm",
			TelemetryUnit.RPM,
			"esp32.engine",
			"Sensor payload failed validation.",
		)

		self.assertEqual(unavailable.status, TelemetryStatus.UNAVAILABLE)
		self.assertEqual(invalid.status, TelemetryStatus.INVALID)
		self.assertIsNone(unavailable.value)
		self.assertIsNone(invalid.value)
		self.assertFalse(unavailable.is_verified_real)
		self.assertFalse(invalid.is_verified_real)


class TelemetrySnapshotTests(unittest.TestCase):
	def test_snapshot_preserves_quality_and_marks_missing_measurements(self):
		valid = _measurement()
		simulated = _measurement(
			1800,
			measurement_id="rpm",
			unit=TelemetryUnit.RPM,
			simulated=True,
		)
		stale = _measurement(
			125.0,
			measurement_id="oil_temperature_c",
			timestamp=NOW - timedelta(seconds=31),
		)
		snapshot = TelemetrySnapshot(
			"vehicle.telemetry",
			{
				"engine_temperature_c": TelemetryUnit.CELSIUS,
				"rpm": TelemetryUnit.RPM,
				"oil_temperature_c": TelemetryUnit.CELSIUS,
				"speed_kmh": TelemetryUnit.KILOMETERS_PER_HOUR,
			},
			(valid, simulated, stale),
		)

		self.assertEqual(snapshot["engine_temperature_c"], valid)
		self.assertTrue(snapshot["engine_temperature_c"].is_verified_real)
		self.assertEqual(snapshot.get_measurement("rpm").status, TelemetryStatus.SIMULATED)
		self.assertFalse(snapshot.get_measurement("rpm").is_verified_real)
		self.assertEqual(snapshot.get_measurement("oil_temperature_c").status, TelemetryStatus.STALE)
		self.assertEqual(snapshot.get_measurement("oil_temperature_c").timestamp, stale.timestamp)
		missing = snapshot.get_measurement("speed_kmh")
		self.assertEqual(missing.status, TelemetryStatus.UNAVAILABLE)
		self.assertIsNone(missing.value)
		self.assertEqual(missing.source_id, "vehicle.telemetry")
		self.assertEqual(len(snapshot), 4)

	def test_snapshot_and_measurements_are_read_only(self):
		snapshot = TelemetrySnapshot(
			"vehicle.telemetry",
			{"rpm": TelemetryUnit.RPM},
			(_measurement(1200, measurement_id="rpm", unit=TelemetryUnit.RPM),),
		)

		with self.assertRaises(TypeError):
			snapshot.measurements["rpm"] = TelemetryMeasurement.unavailable(
				"rpm",
				TelemetryUnit.RPM,
				"vehicle.telemetry",
			)
		with self.assertRaises(TypeError):
			snapshot.expected_units["rpm"] = TelemetryUnit.CELSIUS
		with self.assertRaises(AttributeError):
			snapshot.get_measurement("rpm").value = 0
		with self.assertRaises(KeyError):
			snapshot.get_measurement("undeclared")

	def test_snapshot_rejects_duplicate_unexpected_and_mismatched_measurements(self):
		rpm = _measurement(1200, measurement_id="rpm", unit=TelemetryUnit.RPM)
		expected = {"rpm": TelemetryUnit.RPM}

		with self.assertRaisesRegex(ValueError, "Duplicate"):
			TelemetrySnapshot("vehicle.telemetry", expected, (rpm, rpm))
		with self.assertRaisesRegex(ValueError, "Unexpected"):
			TelemetrySnapshot("vehicle.telemetry", expected, (_measurement(),))
		with self.assertRaisesRegex(ValueError, "Unit mismatch"):
			TelemetrySnapshot(
				"vehicle.telemetry",
				expected,
				(_measurement(1200, measurement_id="rpm", unit=TelemetryUnit.KILOMETER),),
			)

	def test_invalid_and_unavailable_records_can_be_included_in_snapshot(self):
		unavailable = TelemetryMeasurement.unavailable(
			"rpm",
			TelemetryUnit.RPM,
			"esp32.engine",
		)
		invalid = TelemetryMeasurement.invalid(
			"engine_temperature_c",
			TelemetryUnit.CELSIUS,
			"esp32.engine",
			"Temperature field had an invalid type.",
		)
		snapshot = TelemetrySnapshot(
			"vehicle.telemetry",
			{
				"rpm": TelemetryUnit.RPM,
				"engine_temperature_c": TelemetryUnit.CELSIUS,
			},
			(unavailable, invalid),
		)

		self.assertEqual(snapshot["rpm"].status, TelemetryStatus.UNAVAILABLE)
		self.assertEqual(
			snapshot["engine_temperature_c"].status,
			TelemetryStatus.INVALID,
		)


if __name__ == "__main__":
	unittest.main()
