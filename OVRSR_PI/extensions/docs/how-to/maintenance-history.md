# How to use maintenance history

The maintenance API is provided by [`MaintenanceStore`](../../maintenance_history/store.py); UI code should use the store rather than SQLite. The store accepts a caller-selected file path and exposes create, get, chronological list, latest-record, update, and human-confirmed delete operations.

## Create and retrieve records

The store accepts an ISO-8601 date-only value when the time is unknown, or a timezone-aware ISO-8601 date-time (normalized to UTC). It does not infer a time for date-only values. Mileage is optional; when present it must be a non-negative integer in kilometres.

```python
from extensions.maintenance_history import MaintenanceRecordInput, MaintenanceStore

store = MaintenanceStore(database_path)
record = store.create_record(
    MaintenanceRecordInput(
        service_date="2026-10-31T12:30:00+02:00",
        mileage=125000,
        maintenance_type="Oil service",
        description="Changed engine oil and filter",
        parts_used=("engine oil", "oil filter"),
        notes="Checked for leaks after service",
    )
)

same_record = store.get_record(record.record_id)
latest = store.get_last_record()
records = store.list_records(limit=100)  # newest first
older_records = store.list_records(limit=100, offset=100)
```

`list_records(limit=100, offset=0, newest_first=True)` defaults to the newest records. Increase `offset` to access older pages; pass `newest_first=False` when a caller needs the same page in chronological order. `get_last_record()` returns the latest record by its service date. A date-only value has unknown time; the store uses a deterministic date key for sorting without changing the stored value.

On edit, leaving a timestamp unchanged preserves its original stored text, including a legacy offset representation. If the date/time is changed, a timezone-aware value is normalized to UTC. A date-only value remains valid and does not require the user to invent a time.

## Update and delete

`update_record(record_id, MaintenanceRecordInput(...))` validates and replaces the editable record fields. `delete_record()` requires a `HumanDeletionConfirmer` whose `confirm_deletion(record)` returns exactly `True`; a boolean argument is not accepted. The confirmer interface delegates human confirmation to its caller and does not independently prove who confirmed.

The provided Pygame page uses an explicit review step: select a record, press `D`, review the displayed record, then press `Y` to delete or `N`/Escape to cancel. It creates a one-use confirmer tied to the exact record displayed; the store re-reads the record after confirmation and refuses deletion if it changed.

Do not implement a confirmer that simply returns `True` based on AI output, an API flag, or an earlier unrelated confirmation. A future application UI must show the exact record and wait for an explicit human action.

## Use the standalone page

```python
from extensions.maintenance_history import MaintenanceHistoryUI, MaintenanceStore

store = MaintenanceStore(database_path)
page = MaintenanceHistoryUI(store)

# In the application's event loop, only when this page is active:
page.handle_event(event)

# During the draw phase:
page.draw(surface, {"title": title_font, "body": body_font, "small": small_font})
```

The page supports up/down selection, wheel scrolling, `Page Up` for older records, `Page Down` for newer records, `N` new, `E` edit, and `D` delete. Its page status indicates whether further history is available. Forms use Pygame `TEXTINPUT`, Tab to move fields, Enter to save, and Escape to cancel. Pygame needs to be available for event/render calls.

List descriptions, parts, and notes wrap within a scrollable viewport. Edit and delete overlays also wrap and scroll; deletion confirmation displays the record ID, date, mileage, type, description, parts, and notes. Long dialogs can be navigated with the wheel or Page Up/Page Down.

Maintenance records do not create odometer entries. If an application offers a latest odometer value as a convenience, show it only as a suggested mileage and require the user to confirm or edit it.

See [SQLite data ownership](../concepts/data-ownership-and-sqlite.md), [manual integration](manual-integration.md), and the [runbook](../RUNBOOK.md).
