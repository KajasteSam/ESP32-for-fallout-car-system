# Standalone telemetry quality model

This package provides immutable telemetry measurements and read-only snapshots for future adapters, UI components, and assistant tools. It validates measurement identity, type, unit, source, timestamp, freshness, and quality. It is not integrated into Overseer.

## Measurement fields and statuses

Each `TelemetryMeasurement` has a measurement identifier, typed value (or no value), unit, source identifier, timezone-aware timestamp (or no timestamp for data that was not received), status, optional diagnostic, and a simulation marker.
The value constructor requires an explicit `simulated` boolean so an adapter cannot accidentally omit the source classification.

| Status | Meaning | Value retained? | `is_verified_real` |
|---|---|---:|---:|
| `VALID` | Typed value with an aware, non-future timestamp within `max_age`, not marked simulated. | Yes | Yes |
| `STALE` | Typed real value older than `max_age`. | Yes, for inspection | No |
| `SIMULATED` | Value explicitly marked simulated by its producer. | Yes, for simulation/testing | No |
| `UNAVAILABLE` | Expected measurement was not supplied or is unavailable. | No | No |
| `INVALID` | Input was rejected, or its timestamp is in the future. | No | No |

`is_verified_real` means that the value passed this model's type/unit/time checks and was not marked simulated. It does **not** authenticate the source or prove that a physical sensor is real; adapters must accurately identify simulated inputs. No status can override the read-only, no-control boundary.

The default maximum age is 30 seconds; each value can use another positive `timedelta`. Age is compared by instant across timezone offsets. A timestamp exactly at the age limit is valid; a future timestamp becomes `INVALID` and its value is discarded. Timestamps must be timezone-aware and are retained with their provided offset. When a measurement is marked simulated, `SIMULATED` takes precedence over staleness; freshness is not separately represented for a simulated value.

Supported units are the `TelemetryUnit` enum values (`1`, `state`, `bool`, `rpm`, `°C`, `V`, `km/h`, `km`, `%`, and `kPa`). Unknown units and value/unit mismatches are rejected. Numeric values must be finite and cannot be booleans. Text is supported only with the `state` unit; booleans require the `bool` unit. Add a unit to the enum when a future adapter needs a new, well-defined unit.

## Examples

These examples use a fixed clock for repeatability:

```python
from datetime import datetime, timedelta, timezone

from extensions.telemetry_quality import (
    TelemetryMeasurement,
    TelemetrySnapshot,
    TelemetryStatus,
    TelemetryUnit,
)

now = datetime(2026, 10, 31, 12, 0, tzinfo=timezone.utc)

fresh = TelemetryMeasurement(
    "engine_temperature_c",
    92.5,
    TelemetryUnit.CELSIUS,
    "esp32.engine",
    now,
    now=now,
    simulated=False,
)
assert fresh.status is TelemetryStatus.VALID
assert fresh.is_verified_real

stale = TelemetryMeasurement(
    "rpm",
    1800,
    TelemetryUnit.RPM,
    "esp32.engine",
    now - timedelta(seconds=45),
    max_age=timedelta(seconds=30),
    now=now,
    simulated=False,
)
assert stale.status is TelemetryStatus.STALE
assert not stale.is_verified_real

simulated = TelemetryMeasurement(
    "speed_kmh",
    42.0,
    TelemetryUnit.KILOMETERS_PER_HOUR,
    "test.simulator",
    now,
    now=now,
    simulated=True,
)
assert simulated.status is TelemetryStatus.SIMULATED
assert not simulated.is_verified_real

unavailable = TelemetryMeasurement.unavailable(
    "battery_voltage_v",
    TelemetryUnit.VOLT,
    "esp32.body",
    "No voltage sample was received.",
)
assert unavailable.status is TelemetryStatus.UNAVAILABLE
assert unavailable.value is None

snapshot = TelemetrySnapshot(
    "vehicle.telemetry",
    {
        "engine_temperature_c": TelemetryUnit.CELSIUS,
        "rpm": TelemetryUnit.RPM,
        "speed_kmh": TelemetryUnit.KILOMETERS_PER_HOUR,
    },
    (fresh, stale),
)
assert snapshot["engine_temperature_c"].is_verified_real
assert snapshot["rpm"].status is TelemetryStatus.STALE
assert snapshot["speed_kmh"].status is TelemetryStatus.UNAVAILABLE
```

`TelemetryMeasurement.invalid(...)` records a rejected value without retaining it. Construction rejects missing values, invalid/non-finite numeric values, incompatible types and units, malformed identifiers, and naive timestamps. Future timestamps produce an explicit invalid measurement rather than an exception or a valid reading.

## Snapshots and read-only access

`TelemetrySnapshot` is an immutable `Mapping` keyed by measurement identifier. Its `expected_units` declares which measurements belong in that snapshot. Any expected ID omitted by the producer is represented as an `UNAVAILABLE` measurement with no value; it is never filled with zero or treated as valid. Unexpected, duplicate, or unit-mismatched entries are rejected. Each included measurement keeps its own source, timestamp, diagnostic, and status.

Use `snapshot.get_measurement(id)` or `snapshot[id]` to inspect one item. The mapping and each measurement are read-only. Undeclared IDs raise `KeyError`. Serialization/deserialization is not implemented.

## Compatibility with the local assistant

The current assistant contract is [`DataSnapshot`](../local_assistant/contracts.py), which has one status and one `observed_at` timestamp for its entire `data` mapping, plus a `simulated` boolean. It cannot represent different timestamps or quality statuses for fields in one response. This package deliberately does not modify that contract or provide an adapter.

For manual assistant integration, do not collapse measurements with mixed quality into a single `DataSnapshot` marked available. An adapter must preserve per-measurement quality (for example, expose one measurement at a time or manually revise the assistant contract and tools). The current contract also has no unit field, so the adapter must retain unit context or the owner must extend that contract.

| This model | Assistant `DataSnapshot` mapping for one measurement |
|---|---|
| `VALID` | `status="available"`, `simulated=False`, the field/value in `data`, and its timestamp in `observed_at`. |
| `STALE` | `status="stale"`; its value may be supplied for schema validation, but the current toolset suppresses stale data from verified output. |
| `SIMULATED` | `status="unavailable"`, `simulated=True`, and no `data`; the current toolset returns it as unverified/unavailable. |
| `UNAVAILABLE` | `status="unavailable"` and no `data`. |
| `INVALID` | `status="invalid"` and no `data`; the current toolset rejects it as invalid. |

The assistant contract carries only one timestamp/status for its whole mapping. Adapt one measurement at a time or deliberately revise the assistant provider/tools to preserve each field's status and timestamp. Existing assistant tools also enforce their own canonical sensor keys and value bounds.

## Scope and manual integration

This package performs no sensor acquisition, serial communication, ESP32 communication, hardware control, unit conversion, interpolation, database storage, or application/UI/assistant integration. It uses only Python's standard library and has no hardware dependencies.

The project owner must manually select source identifiers and supported units, create measurements from trusted adapter inputs, set freshness limits appropriate to the data, mark simulated sources accurately, and adapt snapshots at the chosen application boundary. Source identifiers are descriptive provenance, not authentication. Run the package tests with:

```sh
python -m unittest discover -s extensions/telemetry_quality/tests -t extensions -v
```
