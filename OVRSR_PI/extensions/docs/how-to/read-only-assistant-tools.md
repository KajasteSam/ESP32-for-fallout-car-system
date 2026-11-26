# How to use the assistant's read-only tools

[`ReadOnlyToolset`](../../local_assistant/tools.py) is an allowlist that adapts explicit providers to tool result objects. It does not open SQLite directly and does not expose vehicle-control, maintenance-write, deletion, or odometer methods.

## Configure providers

The telemetry/diagnostics provider implements `get_current_telemetry()` and `get_recent_diagnostics()`, each returning a `DataSnapshot`. The maintenance provider exposes `source`, `list_records(limit=100, offset=0, newest_first=True)`, and `get_last_record()`; `MaintenanceStore` can provide those read-only methods.

```python
from datetime import datetime, timezone

from extensions.local_assistant import DataSnapshot, ReadOnlyToolset
from extensions.maintenance_history import MaintenanceStore
from extensions.local_assistant.mocks import MockTelemetryProvider

telemetry = MockTelemetryProvider(
    telemetry=DataSnapshot(
        status="available",
        source="example-local-adapter",
        data={"engine_temperature_c": 82.5},
        observed_at=datetime.now(timezone.utc).isoformat(),
    )
)
maintenance = MaintenanceStore(database_path)
tools = ReadOnlyToolset(telemetry=telemetry, maintenance=maintenance)

result = tools.invoke("get_current_telemetry")
```

The example's provider is a test/example value, not real vehicle telemetry. A production adapter must supply actual measured data, an accurate source label, and the measurement timestamp.
For simulated or test data, set `DataSnapshot.simulated=True`; the toolset returns an unavailable result instead of presenting it as verified live data. The marker is a provider assertion, not an independent hardware authenticity check.

## Tools and results

The allowlist contains:

| Tool | Data |
|---|---|
| `get_current_telemetry` | Supported sensor keys and finite numeric ranges, plus optional engine state. |
| `get_recent_diagnostics` | Up to 100 events with code, message, severity, and timezone-aware occurrence time. |
| `get_maintenance_history` | A bounded page of validated maintenance records, ordered chronologically in the result. The toolset requests newest-first from the provider so newer records are not hidden by the page limit. |
| `get_last_maintenance_record` | The latest validated record or an explicit no-record result. |

Tool input schemas accept no arguments. Tool outputs have a common shape: `status`, `provenance`, `source`, `observed_at`, `data`, and `message`. Status distinguishes `available`, `stale`, `unavailable`, and `invalid`. Output schemas are exposed through `tools.definitions`.

Telemetry defaults to a maximum age of 30 seconds; stale, future-dated, missing, malformed, or invalid results cannot verify current vehicle state. Tool failures do not fall through to generated LLM facts. The assistant uses `sensor_data` for telemetry and currently for diagnostics, `maintenance_database` for history, `general_llm` only for exact allowlisted ordinary conversation, and `unverified` when information cannot be verified or safely classified.

`ReadOnlyToolset` is not a general function-calling interface. `LocalAssistant` invokes the selected allowlisted tool based on `Intent`; the LLM does not choose tools and is not given tool objects or database connections. The odometer store is not part of this toolset.

See [interpretation and tools](../concepts/interpretation-and-tools.md), [adding a provider](adding-local-provider.md), and [ADR-0003](../adr/ADR-0003-read-only-assistant-boundary.md).
