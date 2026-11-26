# Standalone diagnostic event history

This package records diagnostic **events** reported by a future trusted source. An event describes something that happened; it is not a current telemetry reading, a maintenance record, or an odometer reading. The component is standalone and is not integrated into Overseer.

## Event model

`DiagnosticEventInput` validates an occurrence with:

- Event type/category, stable diagnostic code, severity (`INFO`, `WARNING`, `ERROR`, or `CRITICAL`), title, description, source identifier, and timezone-aware creation time.
- Optional related measurement identifier.
- Optional measurement value and `TelemetryUnit`; the value and unit must be supplied together and must have compatible types.
- Optional JSON-compatible metadata, deeply frozen before storage.

Metadata accepts JSON primitives, objects with non-empty string keys (up to 128 characters), and arrays/tuples. Nesting is limited to 8 levels, each collection to 128 items, and the encoded metadata to 16 KiB. Non-finite numbers, arbitrary Python objects, invalid keys, and oversized structures are rejected.

The store assigns each occurrence a UUID. A diagnostic code is not unique: repeated codes create separate event records and never overwrite earlier occurrences. Creation timestamps and lifecycle timestamps must be timezone-aware and are normalized to UTC.

## Lifecycle

Every event starts `active`. The supported transitions are:

```text
active -> acknowledged -> resolved
   \--------------------> resolved
```

Acknowledgement records `acknowledged_at`; it does not resolve the event. Resolution records `resolved_at` and is terminal. A resolved event cannot be acknowledged or resolved again. Transition timestamps cannot go backwards. `lifecycle_history` retains the initial active state and each accepted transition; the original event details are never rewritten.

## SQLite persistence

Construct `DiagnosticEventStore` with a caller-supplied file path. It uses the existing `VehicleHistoryDatabase` connection helper, including its per-operation connections, foreign keys, five-second busy timeout, transactions, and repeatable schema initialization. `:memory:` is unsupported because connections are opened per operation.

The component adds these tables to the shared extension SQLite file:

- `diagnostic_events` stores immutable event occurrence details and metadata JSON.
- `diagnostic_event_lifecycle` stores the initial active state and append-only acknowledgement/resolution transitions.

Indexes support chronological ordering and severity/source/code filters. Database constraints and triggers prevent event updates/deletion, lifecycle edits/deletion, and invalid state transitions. Event creation inserts the event and initial lifecycle row in one transaction. Acknowledgement and resolution each append one lifecycle row inside `BEGIN IMMEDIATE`; a failed write rolls back.

Schema setup is additive and idempotent (`CREATE TABLE/INDEX/TRIGGER IF NOT EXISTS`) and records `diagnostic_history` schema version 1. No existing maintenance diagnostic rows are imported or transformed: legacy `vehicle_history` diagnostic rows remain untouched and are distinct from these events.

## Usage

From `OVRSR_PI`:

```python
from datetime import datetime, timezone
from pathlib import Path

from extensions.diagnostic_history import (
    DiagnosticEventInput,
    DiagnosticEventStore,
    DiagnosticSeverity,
)
from extensions.telemetry_quality import TelemetryUnit

store = DiagnosticEventStore(database_path)
event = store.record_event(
    DiagnosticEventInput(
        event_type="vehicle_warning",
        severity=DiagnosticSeverity.WARNING,
        diagnostic_code="ENG_TEMP_HIGH",
        title="Engine temperature warning",
        description="The diagnostic source reported high temperature.",
        source_id="esp32.engine",
        created_at=datetime.now(timezone.utc),
        related_measurement_id="engine_temperature_c",
        measurement_value=105.5,
        measurement_unit=TelemetryUnit.CELSIUS,
        metadata={"source_sequence": 18},
    )
)

# Acknowledgement does not resolve the event.
acknowledged = store.acknowledge_event(event.event_id)
resolved = store.resolve_event(event.event_id)

# Use this facade for read-only assistant/UI queries.
reader = store.read_only()
recent = reader.list_events(limit=20)
```

`database_path` must be supplied by the caller; this package defines no machine-specific path or global configuration. The store surfaces SQLite errors rather than converting failed writes into success-shaped results.

`list_events()` defaults to newest-first, supports chronological oldest-first order, filtering by severity/source/code/lifecycle status, and bounded pagination (`limit` 1–500 with a non-negative offset). `get_event()` and `get_lifecycle_history()` return immutable records. Missing IDs return `None` for `get_event()` and raise `EventNotFoundError` for lifecycle-history lookup.

## Read-only assistant/UI access

Pass `store.read_only()` to future read-only consumers, not the writable store. The reader offers only `get_event`, `get_lifecycle_history`, and `list_events`; it has no acknowledgement, resolution, deletion, or edit methods. It exposes the event description, occurrence time, source, severity, current lifecycle status, lifecycle timestamps, and full transition history. Lifecycle writes must remain an explicit owner/UI operation.

The current assistant `DataSnapshot` is designed for telemetry/diagnostics snapshots, not event history. No assistant tool is added here. A future adapter must present event occurrences as historical records and must not imply that the model detected a fault.

## Separation and limitations

This package only validates and stores events supplied by a caller. It defines no diagnostic thresholds, fault detection, telemetry polling, ESP32/serial transport, hardware control, maintenance creation, odometer update, Pygame UI, or application integration. An optional related measurement is only a reference/context value; recording an event has no side effects on the telemetry-quality, maintenance, or odometer stores.

Manual integration is an owner task. The owner must select and validate a trusted diagnostic source, choose its stable codes and source IDs, choose a shared database path/backup policy, and manually connect the store to application lifecycle/UI/assistant code. The assistant should receive only the read-only facade.

Run the standalone tests from `OVRSR_PI`:

```sh
python -m unittest discover -s extensions/diagnostic_history/tests -t extensions -v
```
