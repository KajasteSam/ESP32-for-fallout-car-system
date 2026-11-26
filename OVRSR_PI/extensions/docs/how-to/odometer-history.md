# How to use odometer history

Odometer readings are independent of maintenance records and are managed through [`OdometerStore`](../../maintenance_history/odometer.py). The initial supported unit is kilometres (`km`).

## Add and retrieve readings

Each reading needs a timezone-aware ISO-8601 timestamp and a non-negative integer mileage. The default source is `manual`; accepted source labels are `manual` and `vehicle_telemetry`.

```python
from extensions.maintenance_history import OdometerReadingInput, OdometerStore

store = OdometerStore(database_path)
reading = store.add_reading(
    OdometerReadingInput(
        recorded_at="2026-10-31T12:30:00+02:00",
        mileage=125000,
        note="Read from the dashboard",
    )
)

history = store.list_readings()
latest = store.get_latest_reading()
```

New timestamps are normalized to UTC. `list_readings(limit=500, offset=0, newest_first=False)` returns effective readings including corrections. Its default returns the latest page in chronological order; `newest_first=True` supports UI pagination. `get_latest_reading()` returns the latest effective entry or `None` when no reading exists.

## Decreasing values and corrections

The store compares a new value with its chronological neighbors while holding a SQLite write transaction. It rejects a reading if it would make the accepted sequence decrease, including when adding an out-of-order timestamp. It does not infer a reset or replacement odometer.

Use the explicit correction operation for a known mistake:

```python
correction = store.correct_reading(
    reading_id=reading.reading_id,
    corrected_mileage=125010,
    reason="Transcription error in the original entry",
)

current = store.get_reading(reading.reading_id)
audit = store.list_corrections(reading.reading_id)
```

A correction is appended to the audit table with the previous value, corrected value, time, and required reason. The effective reading uses the latest correction. Corrections are rejected if they would make the chronological sequence decrease, or if the new value equals the current value.

## Use the standalone page

`OdometerHistoryUI` shows current known mileage, date/time, source, and notes. It supports up/down selection, wheel scrolling, `Page Up`/`Page Down` pagination, `N` for manual entry, and `C` to prepare a correction. The correction must be reviewed and confirmed with `Y`; `N`/Escape cancels it. Text forms use `TEXTINPUT`, Tab, Enter, and Escape.

Select a reading and press `H` to open its read-only correction audit. It displays the reading ID, recorded timestamp, source, original and current effective mileage, and each correction's ID, before/after values, timestamp, and reason. Use the wheel or Page Up/Page Down to scroll; Escape returns to the list. The ordinary UI provides no edit or delete operation for audit entries. The store also exposes `list_corrections(reading_id)` for other callers.

The model accepts `vehicle_telemetry` as a source label for future compatibility, but no telemetry reader or automatic ingestion exists. Do not insert simulated values as measured readings. Odometer writes are not exposed through the AI toolset.

See [odometer validation and corrections](../concepts/odometer-validation-and-corrections.md), [maintenance versus odometer](../concepts/maintenance-and-odometer.md), and the [runbook](../RUNBOOK.md).
