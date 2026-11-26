# Standalone maintenance history and odometer

This package provides independent maintenance-history and odometer components. It is not integrated into the Overseer dashboard, does not read simulated vehicle state, and does not connect to ESP32 telemetry. The project owner remains responsible for any future application integration.

## Architecture

- `MaintenanceStore` owns maintenance CRUD and validation.
- `OdometerStore` owns independent manual/history/correction operations.
- `VehicleHistoryDatabase` owns the configurable SQLite path, connections, and repeatable schema initialization shared by both stores.
- `MaintenanceHistoryUI` and `OdometerHistoryUI` are standalone Pygame event/controller components. They call their store interfaces and do not execute SQL.
- `draw_maintenance_page()`, `draw_odometer_page()`, and `draw_odometer_audit_page()` are renderer-only functions for callers that prefer to own input handling.

The odometer is not derived from maintenance records. A maintenance mileage is optional and is never filled automatically from an odometer reading. There is no automatic telemetry reader.

## Data models and public interfaces

### Maintenance

`MaintenanceRecordInput` contains:

- `service_date`: ISO-8601 date-only value (unknown time) or timezone-aware ISO-8601 date-time (normalized to UTC). The existing field name is retained for compatibility; no time is inferred for a date-only value.
- `mileage`: optional non-negative integer in kilometres.
- `maintenance_type`, `description`, `parts_used`, and optional `notes`.

`MaintenanceRecord` adds a unique `record_id`, `created_at`, and `updated_at`.

`MaintenanceStore(database_path)` exposes `create_record()`, `get_record()`, `list_records()`, `get_last_record()`, `update_record()`, and `delete_record()`. `list_records(limit=100, offset=0, newest_first=True)` returns the newest page by default; offsets expose older pages. Date-only values remain date-only and represent unknown time. A timezone-aware timestamp is normalized to UTC on create or when the date/time is explicitly changed. An unchanged legacy timestamp is preserved exactly during an edit.

All SQL stays inside the storage layer. `delete_record()` requires a `HumanDeletionConfirmer`; the UI component obtains an explicit Y/N action and only then supplies a one-use confirmer tied to the exact record displayed.

### Odometer

`OdometerReadingInput` contains a timezone-aware ISO-8601 `recorded_at`, non-negative integer `mileage`, unit `km`, source `manual` or `vehicle_telemetry`, and optional `note`. Units are currently restricted to kilometres. `OdometerReading` adds a unique ID. `OdometerCorrection` records the previous value, corrected value, time, and required reason.

`OdometerStore(database_path)` exposes:

- `add_reading(input)` — accepts validated readings and rejects any insertion that would make chronological mileage decrease.
- `list_readings(limit=500, offset=0, newest_first=False)` — returns readings with corrections applied. The default returns the latest page in chronological order; `newest_first=True` supports newest-first UI pagination.
- `get_latest_reading()` and `get_reading(reading_id)`.
- `correct_reading(reading_id, corrected_mileage, reason)` — performs an explicit correction only if the resulting chronological sequence remains non-decreasing.
- `list_corrections(reading_id)` — returns preserved correction history.

The storage API accepts `vehicle_telemetry` as a future source label but does not collect or generate telemetry. No value is silently treated as a reset or replacement odometer.

### Pygame interfaces

Both UI controllers accept a store instance and are independent of Overseer application modules:

```python
from maintenance_history import (
	MaintenanceHistoryUI,
	MaintenanceStore,
	OdometerHistoryUI,
	OdometerStore,
)

maintenance_store = MaintenanceStore(database_path)
odometer_store = OdometerStore(database_path)
maintenance_page = MaintenanceHistoryUI(maintenance_store)
odometer_page = OdometerHistoryUI(odometer_store)
```

Call `page.handle_event(event)` for Pygame events and `page.draw(surface, fonts)` when rendering the page. Font mappings must contain `title`, `body`, and `small` Pygame fonts. The maintenance page supports up/down selection, wheel scrolling, `Page Up` for older records, `Page Down` for newer records, `N` new, `E` edit, and `D` delete followed by explicit `Y` confirmation or `N` cancellation. Forms use `TEXTINPUT`, Tab to change fields, Enter to save, and Escape to cancel. Edit and deletion details wrap and scroll; deletion confirmation displays the record identity and stored details.

The odometer page supports up/down selection, wheel scrolling, `Page Up`/`Page Down` pagination, `N` manual entry, `C` correction, and `H` to inspect the selected reading's correction audit. The audit view is read-only and shows reading/correction IDs, original/current values, correction timestamps, and reasons. A correction is shown for review and requires a separate Y/N decision before persistence. Its form uses the same text-input, Tab, Enter, and Escape conventions.

For applications that handle events themselves, use `draw_maintenance_page(surface, fonts, records, selected_index=..., scroll_offset=...)`, `draw_odometer_page(surface, fonts, readings, selected_index=..., scroll_offset=...)`, or `draw_odometer_audit_page(surface, fonts, reading, corrections, scroll_offset=...)`. These functions do not access storage or application state.

## SQLite path and migration

Pass the same explicit file path to both stores; no Overseer runtime path is hardcoded. The database helper creates missing parent directories and uses a fresh SQLite connection per operation. Do not share SQLite connections between threads.

Schema initialization and the recognized legacy migration run in a write transaction. When it finds the existing schema whose maintenance mileage column is `NOT NULL`, it creates the nullable-mileage schema and copies every existing maintenance and diagnostic row, retaining IDs and values. The previous table is kept as `vehicle_history_legacy_v1`; it is not dropped. A failed migration rolls back table changes and leaves the original rows intact. Date-only maintenance values stay date-only to represent unknown time. Odometer tables and indexes are created independently and do not require any maintenance records.

Choose a writable local path and manage backups in the integration layer. `:memory:` is not supported because each operation uses a new connection.

## Dependencies and tests

Persistence, validation, models, and worker-independent UI state use the Python standard library. The rendering and event interfaces require Pygame, already used by the existing project. No dependency manifest or application settings are changed.

From `OVRSR_PI`, run maintenance and odometer tests:

```sh
python -m unittest discover -s extensions/maintenance_history/tests -t extensions -v
```

Run all extension tests:

```sh
python -m unittest discover -s extensions/local_assistant/tests -t extensions -v
python -m unittest discover -s extensions/maintenance_history/tests -t extensions -v
```

Tests use temporary databases and mocked Pygame dependencies; they do not require a display, microphone, ESP32, or network access.

## Future manual integration

The owner may later choose an application-owned local database path, instantiate both stores, and expose each UI controller as a separate route. Existing telemetry must be connected only through a future explicit adapter; this package makes no telemetry calls. If the last odometer value is offered when entering maintenance mileage, present it as a suggested value and require the user to confirm or edit it. Do not assume it is the mileage at the maintenance time.

The maintenance and odometer UI components do not import the existing dashboard, state, controls, navigation, or ESP32 code. No application files have been modified and this extension is not integrated into Overseer.
