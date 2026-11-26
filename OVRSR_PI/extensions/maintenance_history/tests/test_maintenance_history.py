import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from maintenance_history.models import MaintenanceRecordInput
from maintenance_history.maintenance_ui import MaintenanceHistoryUI
from maintenance_history.odometer import (
	OdometerReadingInput,
	OdometerReadingNotFoundError,
	OdometerSequenceError,
	OdometerStore,
)
from maintenance_history.odometer_page import (
	OdometerHistoryUI,
	draw_odometer_page,
	format_odometer_summary,
)
from maintenance_history.pygame_page import (
	draw_maintenance_page,
	format_record_summary,
	wrap_text,
)
from maintenance_history.store import (
	ConfirmationRequiredError,
	MaintenanceStore,
	RecordNotFoundError,
)


class MaintenanceStoreTests(unittest.TestCase):
	def setUp(self):
		self.temp_dir = tempfile.TemporaryDirectory()
		self.database_path = Path(self.temp_dir.name) / "vehicle.sqlite3"
		self.store = MaintenanceStore(self.database_path)

	def tearDown(self):
		self.temp_dir.cleanup()

	def record(self, service_date, mileage, description="Oil and filter change"):
		return MaintenanceRecordInput(
			service_date=_service_datetime(service_date),
			mileage=mileage,
			maintenance_type="Oil service",
			description=description,
			parts_used=("oil filter", "engine oil"),
			notes="Verified after service",
		)

	def test_create_read_and_chronological_order(self):
		later = self.store.create_record(self.record("2026-10-20", 120000, "Later service"))
		earlier = self.store.create_record(self.record("2026-03-10", 115000, "Earlier service"))
		self.assertEqual(
			[record.record_id for record in self.store.list_records(newest_first=False)],
			[earlier.record_id, later.record_id],
		)
		self.assertEqual(
			[record.record_id for record in self.store.list_records()],
			[later.record_id, earlier.record_id],
		)
		self.assertEqual(self.store.get_record(later.record_id), later)
		self.assertEqual(self.store.get_last_record(), later)
		self.assertEqual(later.parts_used, ("oil filter", "engine oil"))

	def test_timezone_offsets_are_ordered_by_instant_and_normalized_to_utc(self):
		later = self.store.create_record(
			self.record("2026-03-10T00:30:00+02:00", 120000, "Later instant")
		)
		earlier = self.store.create_record(
			self.record("2026-03-09T23:00:00+00:00", 115000, "Earlier instant")
		)
		self.assertEqual(later.service_date, "2026-03-09T22:30:00+00:00")
		self.assertEqual(
			[record.record_id for record in self.store.list_records(newest_first=False)],
			[later.record_id, earlier.record_id],
		)
		self.assertEqual(self.store.get_last_record(), earlier)

	def test_date_only_and_unchanged_legacy_timestamp_are_preserved_on_edit(self):
		date_only = self.store.create_record(
			MaintenanceRecordInput("2025-01-02", 90000, "Oil service", "Legacy entry")
		)
		edited_date_only = self.store.update_record(
			date_only.record_id,
			MaintenanceRecordInput("2025-01-02", 90001, "Oil service", "Edited entry"),
		)
		self.assertEqual(edited_date_only.service_date, "2025-01-02")

		with self.store._database.connection() as connection:
			connection.execute(
				"UPDATE vehicle_history SET service_date = ? WHERE record_id = ?",
				("2025-01-03T10:00:00+02:00", date_only.record_id),
			)
		edited_offset = self.store.update_record(
			date_only.record_id,
			MaintenanceRecordInput(
				"2025-01-03T10:00:00+02:00",
				90002,
				"Oil service",
				"Edited without changing time",
			),
		)
		self.assertEqual(edited_offset.service_date, "2025-01-03T10:00:00+02:00")

	def test_failed_update_rolls_back_without_partial_record_changes(self):
		record = self.store.create_record(self.record("2026-03-10", 115000))
		with self.store._database.connection() as connection:
			connection.execute(
				"""
				CREATE TRIGGER reject_maintenance_update
				BEFORE UPDATE ON vehicle_history
				BEGIN
					SELECT RAISE(ABORT, 'forced update failure');
				END
				"""
			)
		with self.assertRaises(sqlite3.IntegrityError):
			self.store.update_record(
				record.record_id,
				self.record("2026-04-10", 116000, "Must not persist"),
			)
		self.assertEqual(self.store.get_record(record.record_id), record)

	def test_newest_first_pagination_exposes_older_records(self):
		start = date(2026, 1, 1)
		for index in range(51):
			self.store.create_record(
				MaintenanceRecordInput(
					(start + timedelta(days=index)).isoformat(),
					1000 + index,
					"Inspection",
					f"Service {index}",
				)
			)
		newest_page = self.store.list_records(limit=50)
		older_page = self.store.list_records(limit=50, offset=50)
		self.assertEqual(len(newest_page), 50)
		self.assertEqual([record.description for record in newest_page[:2]], ["Service 50", "Service 49"])
		self.assertEqual([record.description for record in older_page], ["Service 0"])
		self.assertEqual(self.store.list_records(offset=51), [])

	def test_update_changes_record_and_timestamp(self):
		created = self.store.create_record(self.record("2026-03-10", 115000))
		updated = self.store.update_record(
			created.record_id,
			self.record("2026-04-10", 116000, "Updated service"),
		)
		self.assertEqual(updated.description, "Updated service")
		self.assertEqual(updated.mileage, 116000)
		self.assertNotEqual(updated.updated_at, "")

	def test_optional_mileage_and_date_time_persist_after_reopening(self):
		record = self.store.create_record(
			MaintenanceRecordInput(
				"2026-03-10T09:30:00+02:00",
				None,
				"Inspection",
				"Checked vehicle",
			)
		)
		self.assertIsNone(record.mileage)
		self.assertEqual(record.service_date, "2026-03-10T07:30:00+00:00")
		reopened = MaintenanceStore(self.database_path)
		self.assertEqual(reopened.get_record(record.record_id), record)

	def test_delete_requires_explicit_confirmation(self):
		record = self.store.create_record(self.record("2026-03-10", 115000))
		with self.assertRaises(ConfirmationRequiredError):
			self.store.delete_record(record.record_id)
		with self.assertRaises(TypeError):
			self.store.delete_record(record.record_id, confirmed=True)
		with self.assertRaises(ConfirmationRequiredError):
			self.store.delete_record(record.record_id, confirmer=_Confirmer(False))
		self.assertIsNotNone(self.store.get_record(record.record_id))
		confirmer = _Confirmer(True)
		self.store.delete_record(record.record_id, confirmer=confirmer)
		self.assertEqual(confirmer.record, record)
		self.assertIsNone(self.store.get_record(record.record_id))

	def test_invalid_records_are_rejected_before_persistence(self):
		invalid_records = (
			self.record("not-a-date", 100),
			self.record("2026-01-01", -1),
			MaintenanceRecordInput(_service_datetime("2026-01-01"), True, "Oil", "Description"),
			MaintenanceRecordInput(_service_datetime("2026-01-01"), 100, " ", "Description"),
			MaintenanceRecordInput("2026-01-01T10:00:00", 100, "Oil", "Description"),
		)
		for record in invalid_records:
			with self.subTest(record=record):
				with self.assertRaises((TypeError, ValueError)):
					self.store.create_record(record)
		self.assertEqual(self.store.list_records(), [])

	def test_missing_update_and_delete_raise(self):
		with self.assertRaises(RecordNotFoundError):
			self.store.update_record(1, self.record("2026-03-10", 115000))
		with self.assertRaises(RecordNotFoundError):
			self.store.delete_record(1, confirmer=_Confirmer(True))

	def test_delete_rechecks_record_after_human_confirmation(self):
		record = self.store.create_record(self.record("2026-03-10", 115000))
		confirmer = _MutatingConfirmer(self.store, record.record_id)
		with self.assertRaises(ConfirmationRequiredError):
			self.store.delete_record(record.record_id, confirmer=confirmer)
		updated = self.store.get_record(record.record_id)
		self.assertEqual(updated.description, "Changed while confirmation was pending")

	def test_concurrent_inserts_return_committed_records_with_unique_ids(self):
		def insert_record(index):
			return self.store.create_record(
				self.record("2026-03-10", 115000 + index, f"Concurrent service {index}")
			)

		with ThreadPoolExecutor(max_workers=4) as executor:
			created = list(executor.map(insert_record, range(16)))
		self.assertTrue(all(record is not None for record in created))
		self.assertEqual(len({record.record_id for record in created}), 16)
		self.assertEqual(len(self.store.list_records()), 16)

	def test_history_limit_is_validated(self):
		for limit in (0, 501, True):
			with self.subTest(limit=limit):
				with self.assertRaises(ValueError):
					self.store.list_records(limit)

	def test_existing_database_migrates_without_losing_records(self):
		legacy_path = Path(self.temp_dir.name) / "legacy.sqlite3"
		connection = sqlite3.connect(legacy_path)
		try:
			connection.execute("BEGIN")
			connection.execute(
				"""
				CREATE TABLE vehicle_history (
					record_id INTEGER PRIMARY KEY AUTOINCREMENT,
					entry_type TEXT NOT NULL CHECK (entry_type IN ('maintenance', 'diagnostic')),
					service_date TEXT NOT NULL,
					mileage INTEGER NOT NULL CHECK (mileage >= 0),
					maintenance_type TEXT,
					description TEXT NOT NULL,
					parts_used_json TEXT NOT NULL DEFAULT '[]',
					notes TEXT NOT NULL DEFAULT '',
					diagnostic_code TEXT,
					severity TEXT,
					created_at TEXT NOT NULL,
					updated_at TEXT NOT NULL,
					CHECK (
						(entry_type = 'maintenance' AND maintenance_type IS NOT NULL
							AND diagnostic_code IS NULL)
						OR (entry_type = 'diagnostic' AND diagnostic_code IS NOT NULL)
					)
				)
				"""
			)
			connection.execute(
				"""
				INSERT INTO vehicle_history VALUES
					(1, 'maintenance', '2025-01-02', 90000, 'Oil service',
						'Legacy maintenance', '[]', '', NULL, NULL, 'created', 'updated'),
					(2, 'diagnostic', '2025-01-03', 90001, NULL,
						'Legacy diagnostic', '[]', '', 'P0001', 'low', 'created', 'updated')
				"""
			)
			connection.commit()
		finally:
			connection.close()
		migrated = MaintenanceStore(legacy_path)
		self.assertEqual(migrated.get_record(1).description, "Legacy maintenance")
		self.assertEqual(migrated.get_record(1).service_date, "2025-01-02")
		connection = sqlite3.connect(legacy_path)
		try:
			self.assertEqual(
				connection.execute(
					"SELECT COUNT(*) FROM vehicle_history_legacy_v1"
				).fetchone()[0],
				2,
			)
			self.assertEqual(
				connection.execute(
					"SELECT COUNT(*) FROM vehicle_history WHERE entry_type = 'diagnostic'"
				).fetchone()[0],
				1,
			)
			self.assertEqual(
				connection.execute(
					"SELECT record_id FROM vehicle_history ORDER BY record_id"
				).fetchall(),
				[(1,), (2,)],
			)
		finally:
			connection.close()
		MaintenanceStore(legacy_path)
		self.assertEqual(len(migrated.list_records()), 1)

	def test_failed_migration_rolls_back_without_discarding_legacy_data(self):
		legacy_path = Path(self.temp_dir.name) / "invalid_legacy.sqlite3"
		connection = sqlite3.connect(legacy_path)
		try:
			connection.execute(
				"""
				CREATE TABLE vehicle_history (
					record_id INTEGER PRIMARY KEY AUTOINCREMENT,
					entry_type TEXT NOT NULL,
					service_date TEXT NOT NULL,
					mileage INTEGER NOT NULL,
					maintenance_type TEXT,
					description TEXT NOT NULL,
					parts_used_json TEXT NOT NULL DEFAULT '[]',
					notes TEXT NOT NULL DEFAULT '',
					diagnostic_code TEXT,
					severity TEXT,
					created_at TEXT NOT NULL,
					updated_at TEXT NOT NULL
				)
				"""
			)
			connection.execute(
				"""
				INSERT INTO vehicle_history VALUES
					(7, 'maintenance', '2025-01-02', 90000, NULL,
						'Invalid legacy row', '[]', '', NULL, NULL, 'created', 'updated')
				"""
			)
			connection.commit()
		finally:
			connection.close()

		with self.assertRaises(sqlite3.IntegrityError):
			MaintenanceStore(legacy_path)
		connection = sqlite3.connect(legacy_path)
		try:
			tables = {
				row[0]
				for row in connection.execute(
					"SELECT name FROM sqlite_master WHERE type = 'table'"
				)
			}
			self.assertIn("vehicle_history", tables)
			self.assertNotIn("vehicle_history_legacy_v1", tables)
			self.assertNotIn("odometer_readings", tables)
			self.assertEqual(
				connection.execute(
					"SELECT record_id, description FROM vehicle_history"
				).fetchall(),
				[(7, "Invalid legacy row")],
			)
			connection.execute(
				"UPDATE vehicle_history SET maintenance_type = 'Inspection' WHERE record_id = 7"
			)
			connection.commit()
		finally:
			connection.close()

		migrated = MaintenanceStore(legacy_path)
		self.assertEqual(migrated.get_record(7).description, "Invalid legacy row")

	def test_page_summary_uses_persisted_record_fields(self):
		record = self.store.create_record(self.record("2026-03-10", 115000))
		summary = format_record_summary(record)
		self.assertIn("2026-03-10", summary)
		self.assertIn("115,000 km", summary)
		self.assertIn("engine oil", summary)

	def test_pygame_page_draws_without_touching_application_routing(self):
		record = self.store.create_record(self.record("2026-03-10", 115000))
		surface = _FakeSurface()
		fonts = {
			"title": _FakeFont(),
			"body": _FakeFont(),
			"small": _FakeFont(),
		}
		pygame = SimpleNamespace(
			draw=SimpleNamespace(rect=lambda *args: None),
		)
		with patch.dict("sys.modules", {"pygame": pygame}):
			draw_maintenance_page(
				surface,
				fonts,
				[record],
				selected_index=0,
				status_message="Loaded from SQLite",
			)
		self.assertGreaterEqual(len(surface.blits), 5)

	def test_long_entries_wrap_and_page_scrolls_inside_its_viewport(self):
		long_description = "component " * 180
		long_parts = tuple(f"replacement part {index} " * 8 for index in range(10))
		record = self.store.create_record(
			MaintenanceRecordInput(
				_service_datetime("2026-03-10"),
				115000,
				"Long service",
				long_description,
				long_parts,
				"long notes " * 150,
			)
		)
		font = _FakeFont()
		wrapped = wrap_text("x" * 200, font, 80)
		self.assertGreater(len(wrapped), 1)
		self.assertTrue(all(font.size(line)[0] <= 80 for line in wrapped))

		surface = _FakeSurface()
		fonts = {"title": font, "body": font, "small": font}
		pygame = SimpleNamespace(draw=SimpleNamespace(rect=lambda *args: None))
		with patch.dict("sys.modules", {"pygame": pygame}):
			draw_maintenance_page(surface, fonts, [record], scroll_offset=0)
			first_page_text = [rendered for rendered, _ in surface.blits]
			surface.blits.clear()
			draw_maintenance_page(surface, fonts, [record], scroll_offset=100)
		scrolled_text = [rendered for rendered, _ in surface.blits]
		self.assertNotEqual(first_page_text, scrolled_text)
		self.assertIsNone(surface.clip)


class OdometerStoreTests(unittest.TestCase):
	def setUp(self):
		self.temp_dir = tempfile.TemporaryDirectory()
		self.database_path = Path(self.temp_dir.name) / "vehicle.sqlite3"
		self.store = OdometerStore(self.database_path)

	def tearDown(self):
		self.temp_dir.cleanup()

	def reading(self, recorded_at, mileage, **kwargs):
		return OdometerReadingInput(recorded_at, mileage, **kwargs)

	def test_manual_entries_are_chronological_and_latest_is_valid(self):
		later = self.store.add_reading(
			self.reading("2026-03-10T12:00:00+00:00", 120000)
		)
		earlier = self.store.add_reading(
			self.reading("2026-03-10T10:00:00+00:00", 110000)
		)
		self.assertEqual(
			[reading.reading_id for reading in self.store.list_readings()],
			[earlier.reading_id, later.reading_id],
		)
		self.assertEqual(self.store.get_latest_reading(), later)
		self.assertEqual(earlier.source, "manual")
		self.assertEqual(earlier.unit, "km")

	def test_timezone_offsets_are_normalized_before_sequence_checks(self):
		first = self.store.add_reading(
			self.reading("2026-03-10T12:00:00+02:00", 100)
		)
		second = self.store.add_reading(
			self.reading("2026-03-10T10:30:00+00:00", 110)
		)
		self.assertEqual(first.recorded_at, "2026-03-10T10:00:00+00:00")
		self.assertEqual(
			[reading.reading_id for reading in self.store.list_readings()],
			[first.reading_id, second.reading_id],
		)

	def test_invalid_mileage_timestamp_unit_and_source_are_rejected(self):
		invalid = (
			self.reading("2026-03-10T10:00:00+00:00", -1),
			self.reading("2026-03-10T10:00:00+00:00", True),
			self.reading("2026-03-10T10:00:00+00:00", 12.5),
			self.reading("2026-03-10T10:00:00", 100),
			self.reading("2026-03-10T10:00:00+00:00", 100, unit="mi"),
			self.reading("2026-03-10T10:00:00+00:00", 100, source="gps"),
		)
		for reading in invalid:
			with self.subTest(reading=reading):
				with self.assertRaises((TypeError, ValueError)):
					self.store.add_reading(reading)
		self.assertEqual(self.store.list_readings(), [])

	def test_decreasing_or_out_of_order_readings_are_rejected(self):
		self.store.add_reading(self.reading("2026-03-10T10:00:00+00:00", 100))
		self.store.add_reading(self.reading("2026-03-10T11:00:00+00:00", 200))
		with self.assertRaises(OdometerSequenceError):
			self.store.add_reading(self.reading("2026-03-10T12:00:00+00:00", 199))
		with self.assertRaises(OdometerSequenceError):
			self.store.add_reading(self.reading("2026-03-10T10:30:00+00:00", 201))
		self.assertEqual(len(self.store.list_readings()), 2)

	def test_correction_is_explicit_and_preserves_correction_history(self):
		first = self.store.add_reading(
			self.reading("2026-03-10T10:00:00+00:00", 100)
		)
		later = self.store.add_reading(
			self.reading("2026-03-10T11:00:00+00:00", 120)
		)
		correction = self.store.correct_reading(first.reading_id, 110, "Transcription error")
		self.assertEqual(correction.previous_mileage, 100)
		self.assertEqual(correction.corrected_mileage, 110)
		self.assertEqual(self.store.get_reading(first.reading_id).mileage, 110)
		self.assertEqual(self.store.get_latest_reading().mileage, later.mileage)
		self.assertEqual(self.store.list_corrections(first.reading_id), [correction])
		with self.assertRaises(OdometerSequenceError):
			self.store.correct_reading(first.reading_id, 121, "Would exceed next reading")
		with self.assertRaises(ValueError):
			self.store.correct_reading(first.reading_id, 110, "No actual correction")
		with self.assertRaises(OdometerReadingNotFoundError):
			self.store.correct_reading(999, 110, "Missing reading")

	def test_odometer_is_independent_and_persists_after_reopening(self):
		entry = self.store.add_reading(
			self.reading(
				"2026-03-10T10:00:00+00:00",
				100,
				note="Manual dashboard reading",
			)
		)
		self.store.correct_reading(entry.reading_id, 101, "Corrected typo")
		reopened = OdometerStore(self.database_path)
		self.assertEqual(reopened.get_latest_reading().mileage, 101)
		self.assertEqual(len(reopened.list_corrections(entry.reading_id)), 1)
		self.assertEqual(MaintenanceStore(self.database_path).list_records(), [])
		self.assertIn("manual", format_odometer_summary(reopened.get_latest_reading()))


class StandaloneMaintenanceUITests(unittest.TestCase):
	def setUp(self):
		self.temp_dir = tempfile.TemporaryDirectory()
		self.store = MaintenanceStore(Path(self.temp_dir.name) / "vehicle.sqlite3")
		self.pygame = _fake_pygame()
		self.patched_pygame = patch.dict("sys.modules", {"pygame": self.pygame})
		self.patched_pygame.start()

	def tearDown(self):
		self.patched_pygame.stop()
		self.temp_dir.cleanup()

	def test_input_validation_crud_and_human_confirmation_workflow(self):
		ui = MaintenanceHistoryUI(
			self.store,
			now_provider=lambda: datetime(2026, 3, 10, 10, tzinfo=timezone.utc),
		)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_n), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN), self.pygame)
		self.assertEqual(ui.mode, "form")
		self.assertTrue(ui.status_message)

		_fields = (
			("mileage", "123000"),
			("maintenance_type", "Oil service"),
			("description", "Oil and filter change"),
			("parts_used", "oil filter, engine oil"),
			("notes", "Checked after service"),
		)
		for name, text in _fields:
			ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_TAB), self.pygame)
			ui.handle_event(_event(self.pygame.TEXTINPUT, text=text), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN), self.pygame)
		self.assertEqual(len(self.store.list_records()), 1)
		record = self.store.list_records()[0]
		self.assertEqual(record.mileage, 123000)

		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_e), self.pygame)
		for _ in range(3):
			ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_TAB), self.pygame)
		for _ in record.description:
			ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_BACKSPACE), self.pygame)
		ui.handle_event(_event(self.pygame.TEXTINPUT, text="Updated service"), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN), self.pygame)
		self.assertEqual(self.store.get_record(record.record_id).description, "Updated service")

		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_d), self.pygame)
		ui.draw(_FakeSurface(), {"title": _FakeFont(), "body": _FakeFont(), "small": _FakeFont()})
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_n), self.pygame)
		self.assertIsNotNone(self.store.get_record(record.record_id))
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_d), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_y), self.pygame)
		self.assertIsNone(self.store.get_record(record.record_id))

	def test_editing_date_only_record_does_not_require_a_time(self):
		record = self.store.create_record(
			MaintenanceRecordInput("2025-01-02", 90000, "Inspection", "Legacy entry")
		)
		ui = MaintenanceHistoryUI(self.store)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_e), self.pygame)
		self.assertEqual(ui.mode, "form")
		self.assertEqual(ui._fields["service_date"], "2025-01-02")
		ui._fields["description"] = "Updated without inventing a time"
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN), self.pygame)
		updated = self.store.get_record(record.record_id)
		self.assertEqual(updated.service_date, "2025-01-02")
		self.assertEqual(updated.description, "Updated without inventing a time")

	def test_ui_pages_to_older_maintenance_records(self):
		start = date(2026, 1, 1)
		for index in range(51):
			self.store.create_record(
				MaintenanceRecordInput(
					(start + timedelta(days=index)).isoformat(),
					1000 + index,
					"Inspection",
					f"Service {index}",
				)
			)
		ui = MaintenanceHistoryUI(self.store)
		self.assertEqual(ui.records[0].description, "Service 50")
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_PAGEUP), self.pygame)
		self.assertEqual(ui.records[0].description, "Service 0")
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_PAGEDOWN), self.pygame)
		self.assertEqual(ui.records[0].description, "Service 50")

	def test_long_edit_and_delete_dialogs_can_be_scrolled(self):
		record = self.store.create_record(
			MaintenanceRecordInput(
				"2026-03-10",
				115000,
				"Inspection",
				"START " + ("maintenance detail " * 100) + "DESCRIPTION-TAIL",
				("part " * 30 + "PART-TAIL",),
				("note detail " * 220) + "NOTES-TAIL",
			)
		)
		ui = MaintenanceHistoryUI(self.store)
		fonts = {"title": _FakeFont(), "body": _FakeFont(), "small": _FakeFont()}
		surface = _FakeSurface()

		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_d), self.pygame)
		ui.draw(surface, fonts)
		initial_confirmation = [text for text, _ in surface.blits]
		self.assertIn(f"Record ID: {record.record_id}", initial_confirmation)
		for _ in range(10):
			ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_PAGEDOWN), self.pygame)
		surface.blits.clear()
		ui.draw(surface, fonts)
		self.assertTrue(any("NOTES-TAIL" in text for text, _ in surface.blits))

		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_n), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_e), self.pygame)
		surface.blits.clear()
		ui.draw(surface, fonts)
		self.assertEqual(ui._dialog_scroll_offset, 0)
		for _ in range(10):
			ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_PAGEDOWN), self.pygame)
		surface.blits.clear()
		ui.draw(surface, fonts)
		self.assertTrue(any("NOTES-TAIL" in text for text, _ in surface.blits))


class StandaloneOdometerUITests(unittest.TestCase):
	def setUp(self):
		self.temp_dir = tempfile.TemporaryDirectory()
		self.store = OdometerStore(Path(self.temp_dir.name) / "vehicle.sqlite3")
		self.pygame = _fake_pygame()
		self.patched_pygame = patch.dict("sys.modules", {"pygame": self.pygame})
		self.patched_pygame.start()

	def tearDown(self):
		self.patched_pygame.stop()
		self.temp_dir.cleanup()

	def test_manual_input_validation_and_correction_confirmation(self):
		first = self.store.add_reading(
			OdometerReadingInput("2026-03-10T10:00:00+00:00", 100)
		)
		self.store.add_reading(OdometerReadingInput("2026-03-10T11:00:00+00:00", 120))
		ui = OdometerHistoryUI(
			self.store,
			now_provider=lambda: datetime(2026, 3, 10, 12, tzinfo=timezone.utc),
		)

		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_n), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_TAB), self.pygame)
		ui.handle_event(_event(self.pygame.TEXTINPUT, text="-1"), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_TAB), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN), self.pygame)
		self.assertEqual(ui.mode, "new_reading")
		self.assertIn("non-negative", ui.status_message)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_TAB), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_TAB), self.pygame)
		for _ in range(2):
			ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_BACKSPACE), self.pygame)
		ui.handle_event(_event(self.pygame.TEXTINPUT, text="130"), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_TAB), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN), self.pygame)
		self.assertEqual(self.store.get_latest_reading().mileage, 130)

		ui._selected_index = 2
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_c), self.pygame)
		for _ in range(3):
			ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_BACKSPACE), self.pygame)
		ui.handle_event(_event(self.pygame.TEXTINPUT, text="110"), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_TAB), self.pygame)
		ui.handle_event(_event(self.pygame.TEXTINPUT, text="Corrected typo"), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN), self.pygame)
		self.assertEqual(ui.mode, "confirm_correction")
		ui.draw(
			_FakeSurface(),
			{"title": _FakeFont(), "body": _FakeFont(), "small": _FakeFont()},
		)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_n), self.pygame)
		self.assertEqual(self.store.get_reading(first.reading_id).mileage, 100)

		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_c), self.pygame)
		for _ in range(3):
			ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_BACKSPACE), self.pygame)
		ui.handle_event(_event(self.pygame.TEXTINPUT, text="110"), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_TAB), self.pygame)
		ui.handle_event(_event(self.pygame.TEXTINPUT, text="Corrected typo"), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN), self.pygame)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_y), self.pygame)
		self.assertEqual(self.store.get_reading(first.reading_id).mileage, 110)
		self.assertEqual(len(self.store.list_corrections(first.reading_id)), 1)

	def test_correction_audit_is_visible_and_read_only(self):
		reading = self.store.add_reading(
			OdometerReadingInput("2026-03-10T10:00:00+00:00", 100)
		)
		reason = ("Transcription error " * 40) + "AUDIT-TAIL"
		correction = self.store.correct_reading(reading.reading_id, 105, reason)
		ui = OdometerHistoryUI(self.store)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_h), self.pygame)
		self.assertEqual(ui.mode, "audit")
		surface = _FakeSurface()
		ui.draw(surface, {"title": _FakeFont(), "body": _FakeFont(), "small": _FakeFont()})
		rendered_text = "\n".join(text for text, _ in surface.blits)
		self.assertIn(f"Reading ID: {reading.reading_id}", rendered_text)
		self.assertIn("Original reading: 100 km", rendered_text)
		self.assertIn("Current effective reading: 105 km", rendered_text)
		self.assertIn(f"Correction ID {correction.correction_id}", rendered_text)
		self.assertIn(correction.corrected_at, rendered_text)
		self.assertIn("Transcription error", rendered_text)
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_PAGEDOWN), self.pygame)
		surface.blits.clear()
		ui.draw(surface, {"title": _FakeFont(), "body": _FakeFont(), "small": _FakeFont()})
		self.assertIn("AUDIT-TAIL", "\n".join(text for text, _ in surface.blits))

		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_d), self.pygame)
		self.assertEqual(ui.mode, "audit")
		self.assertEqual(self.store.list_corrections(reading.reading_id), [correction])
		ui.handle_event(_event(self.pygame.KEYDOWN, key=self.pygame.K_ESCAPE), self.pygame)
		self.assertEqual(ui.mode, "list")
		self.assertFalse(hasattr(self.store, "update_correction"))
		self.assertFalse(hasattr(self.store, "delete_correction"))

	def test_long_odometer_notes_wrap_and_scroll(self):
		self.store.add_reading(
			OdometerReadingInput(
				"2026-03-10T10:00:00+00:00",
				100,
				note="inspection detail " * 90,
			)
		)
		surface = _FakeSurface(size=(640, 480))
		font = _FakeFont()
		fonts = {"title": font, "body": font, "small": font}
		draw_odometer_page(surface, fonts, self.store.list_readings(), scroll_offset=0)
		first_page = [rendered for rendered, _ in surface.blits]
		surface.blits.clear()
		draw_odometer_page(surface, fonts, self.store.list_readings(), scroll_offset=100)
		self.assertNotEqual(first_page, [rendered for rendered, _ in surface.blits])
		self.assertIsNone(surface.clip)


def _service_datetime(value: str) -> str:
	if len(value) == 10:
		return f"{value}T12:00:00+00:00"
	return value


def _event(event_type: int, **attributes: object) -> SimpleNamespace:
	return SimpleNamespace(type=event_type, **attributes)


def _fake_pygame() -> SimpleNamespace:
	return SimpleNamespace(
		KEYDOWN=1,
		TEXTINPUT=2,
		MOUSEWHEEL=3,
		K_UP=1001,
		K_DOWN=1002,
		K_PAGEUP=1003,
		K_PAGEDOWN=1004,
		K_n=ord("n"),
		K_e=ord("e"),
		K_d=ord("d"),
		K_c=ord("c"),
		K_h=ord("h"),
		K_y=ord("y"),
		K_ESCAPE=27,
		K_TAB=9,
		K_BACKSPACE=8,
		K_RETURN=13,
		draw=SimpleNamespace(rect=lambda *args: None),
		key=SimpleNamespace(start_text_input=lambda: None, stop_text_input=lambda: None),
	)


class _FakeFont:
	def render(self, text, antialias, color):
		return text

	def size(self, text):
		return len(text) * 8, 20

	def get_height(self):
		return 20


class _FakeSurface:
	def __init__(self, size=(1024, 768)):
		self.blits = []
		self.clip = None
		self.size = size

	def get_size(self):
		return self.size

	def fill(self, color):
		self.color = color

	def blit(self, rendered, position):
		self.blits.append((rendered, position))

	def get_clip(self):
		return self.clip

	def set_clip(self, clip):
		self.clip = clip


class _Confirmer:
	def __init__(self, confirmed):
		self.confirmed = confirmed
		self.record = None

	def confirm_deletion(self, record):
		self.record = record
		return self.confirmed


class _MutatingConfirmer:
	def __init__(self, store, record_id):
		self.store = store
		self.record_id = record_id

	def confirm_deletion(self, record):
		self.store.update_record(
			self.record_id,
			MaintenanceRecordInput(
				record.service_date,
				record.mileage,
				record.maintenance_type,
				"Changed while confirmation was pending",
			),
		)
		return True


if __name__ == "__main__":
	unittest.main()
