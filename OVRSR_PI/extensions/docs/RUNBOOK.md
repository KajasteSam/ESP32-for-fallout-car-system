# Standalone extensions runbook

This runbook covers the extension packages only. It does not configure or start the Overseer application, connect to vehicle hardware, or install AI models. The extensions remain **not integrated** into the main application.

## Dependencies and health checks

The extension Python code uses standard-library modules for assistant contracts, local adapters, SQLite storage, and worker coordination. Pygame is needed by the page controllers/renderers at runtime. The local assistant adapters require separately provisioned software and files: a llama.cpp server and model for LLM requests, a whisper.cpp executable/model for STT, and a Piper executable/voice model plus local audio-player executable for Piper TTS. The default executable names are `whisper-cli`, `piper`, and `aplay`; callers can configure alternatives. Piper also requires the model's adjacent `.onnx.json` file. `espeak-ng` remains an optional TTS fallback and is used only when explicitly enabled. Wake-word detection and microphone capture are not included. No dependency manifest or runtime model downloader is included.

From `OVRSR_PI`, check the package imports:

```sh
python -c "from extensions.local_assistant import AssistantWorker, LocalAssistant; from extensions.maintenance_history import MaintenanceStore, OdometerStore; print('extension imports OK')"
```

This checks Python imports only; it does not check Pygame, audio devices, a model, telemetry, or database write permissions. The import form assumes the `OVRSR_PI` project directory is on `sys.path`, as it is when running a script from that directory.

Whisper/Piper adapter construction checks configured executable/model paths. The llama.cpp adapter validates its endpoint/settings but cannot check whether the server is running or has loaded the requested model. None of the adapters validates model compatibility with target hardware or tests a microphone, speaker, or audio player. The llama.cpp adapter accepts only an HTTP localhost/loopback endpoint, disables proxies, rejects redirects, and has no cloud fallback. For setup fields and unverified example commands, see [local provider setup](how-to/adding-local-provider.md).

Run the standalone extension test commands from `OVRSR_PI`:

```sh
python -m unittest discover -s extensions/local_assistant/tests -t extensions -v
python -m unittest discover -s extensions/maintenance_history/tests -t extensions -v
python -m unittest discover -s extensions/telemetry_quality/tests -t extensions -v
python -m unittest discover -s extensions/diagnostic_history/tests -t extensions -v
```

Tests use mocks and temporary databases; they do not validate actual audio hardware, physical Pygame display integration, model performance, ESP32 connectivity, or Raspberry Pi 5 suitability.

See [Running and extending tests](how-to/run-and-test.md) for coverage areas and test boundaries.

## Initialize and locate SQLite data

The caller supplies the path to `MaintenanceStore(database_path)`, `OdometerStore(database_path)`, and `DiagnosticEventStore(database_path)`. There is no hardcoded Overseer runtime path and no default path. The parent directory is created if needed. Pass the same file path to these stores when they should share the extension database.

Constructing any store initializes the shared extension schema. It creates a new file/schema as needed, or checks and migrates a recognized legacy maintenance table. `:memory:` is unsupported because each operation opens a fresh connection. Connections use a five-second SQLite busy timeout and are closed after each operation. Diagnostic events use separate `diagnostic_events` and `diagnostic_event_lifecycle` tables; legacy diagnostic rows in `vehicle_history` are not converted.

Choose a writable, backed-up local path in the future application integration layer. The project should decide the actual location, owner, permissions, and retention policy; no Pi runtime path has been verified here.

If initialization reports an unrecognized schema or an existing `vehicle_history_legacy_v1` table, it refuses to replace data. Stop and inspect/backup the database rather than deleting or renaming tables. The migration test verifies preservation of maintenance and legacy diagnostic rows in the expected schema. Diagnostic event schema creation is additive and idempotent.

## Back up and restore

Stop application writes before restoring a database. Python's SQLite backup API copies a consistent database without relying on a filesystem copy of a live SQLite file. The following procedure uses the standard library:

```python
import sqlite3
from contextlib import closing

def copy_database(source_path, destination_path):
    with closing(sqlite3.connect(source_path)) as source:
        with closing(sqlite3.connect(destination_path)) as destination:
            source.backup(destination)

# Backup:
copy_database(database_path, backup_path)

# Restore while the application is stopped:
copy_database(backup_path, database_path)
```

Use a distinct backup path for backup creation. Restore overwrites the destination database contents; retain a separate pre-restore backup and verify the restored database before resuming writes. The SQLite backup/restore procedure was exercised against temporary extension databases. Backup retention, off-device copies, and recovery time have not been configured.

## Assistant worker operation

The application owns the assistant worker lifecycle. Call `start()` once, submit work from an event/action, and poll `poll_results()` from the normal Pygame loop. A `listen` request's wake-word provider must honor the finite timeout. A result with `turn is None` and no error means the wake provider did not activate; it is not a provider failure.

The request queue is bounded (default 32); submitting when full raises `RuntimeError`. Results contain `request_id`, `operation`, and either a turn or `error_type`/`error_message`. Present provider failures as failures; do not send them to the LLM as a fallback.

Call `stop()` during application shutdown. It stops accepting work and returns pending requests as `WorkerStopped`; an operation already in a provider call is not cancelled. `stop(wait=True, timeout=...)` has a bounded wait and can return `False` if that call has not finished. Do not join the worker from the UI event loop.

## Telemetry and assistant failures

There is no live telemetry provider in the inspected Pi application. The current app state includes simulated values; they must not be presented as measured vehicle data. A future adapter must set `DataSnapshot.simulated=True` for simulated values; the toolset rejects those as unavailable, but it cannot independently verify the provider's simulation marker. When a provider has no data, returns malformed data, reports stale data, or raises an expected connection/timeout error, the toolset returns an unavailable/stale/invalid result and the assistant responds that the information cannot be verified.

The default maximum telemetry age is 30 seconds; the toolset constructor can change this. Missing, invalid, future-dated, or stale samples are not valid current measurements. General LLM text is marked `general_llm` and unverified; it is not a substitute for vehicle readings or history.

If the worker returns an error, inspect the error type/message in application diagnostics. For local adapters, check the configured executable/model paths and version-specific CLI options. Llama.cpp connection, timeout, HTTP, generation, and response-shape failures are reported explicitly; verify that the separately managed server is running at the configured loopback URL. Whisper errors identify unavailable executable/audio source, timeout, process failure, or invalid transcript. Piper errors identify synthesis/playback failures; check its `.onnx.json` companion and configured player. `espeak-ng` fallback is not automatic: verify that `with_espeak_fallback(..., enabled=True)` was intentionally configured. Do not retry indefinitely in the event loop. These checks do not establish that the models or audio hardware work on the target Pi.

## Diagnostic event persistence problems

| Symptom | Interpretation and safe response |
|---|---|
| Event creation/lifecycle write raises `sqlite3.Error` | The transaction rolls back; surface the error and inspect database path/permissions, locks, constraints, and diagnostic logs. Do not retry blindly or report success. |
| Event is still active after acknowledgement | Acknowledgement intentionally does not resolve an event. Resolution is a separate explicit lifecycle operation. |
| Repeated diagnostic code appears more than once | Each occurrence receives its own UUID and is preserved; filter by code and order/page the results. |
| Lifecycle transition is rejected | Only active→acknowledged, active→resolved, and acknowledged→resolved are allowed. Resolved events are terminal; review the stored lifecycle history rather than changing/deleting it. |
| Read-only consumer cannot acknowledge/resolve | `DiagnosticEventReader` intentionally exposes queries only. Route an explicit user action through the owner-controlled `DiagnosticEventStore`, never through the assistant reader. |
| Old `vehicle_history` diagnostic row is absent from event queries | The legacy maintenance/diagnostic table is a different record model. It is preserved but is not migrated into `diagnostic_events`. |

See [diagnostic event history](../diagnostic_history/README.md) and [ADR-0008](adr/ADR-0008-diagnostic-event-history.md).

## Maintenance and odometer persistence problems

| Symptom | Interpretation and safe response |
|---|---|
| SQLite `OperationalError` or locked database | An operation may have exceeded the five-second busy timeout or the file may not be writable. Check the chosen local path and concurrent writers; do not suppress the exception. |
| Schema not recognized | Initialization rejects an unknown `vehicle_history` structure without changing it. Back up and inspect the file before any manual migration. |
| Legacy migration refuses to proceed | If `vehicle_history_legacy_v1` already exists, the code refuses to overwrite either table. Preserve both tables and investigate. |
| Maintenance mileage omitted | This is valid; the value remains unknown and is not inferred from odometer history. |
| Decreasing/out-of-order odometer reading | `OdometerSequenceError` rejects a reading/correction that would make chronological mileage decrease. It does not infer a reset or replacement odometer. |
| Odometer correction details | Select the reading and press `H` to open its read-only correction audit; use the wheel or Page Up/Page Down to scroll, and Escape to return. The store's `list_corrections(reading_id)` remains available to other callers. |
| Pygame import/render failure | Pygame is required for actual UI event/render calls. The mocked UI tests do not establish that the main app's display/font setup is compatible. |

See [Maintenance history](how-to/maintenance-history.md), [Odometer history](how-to/odometer-history.md), and [SQLite data ownership](concepts/data-ownership-and-sqlite.md).

## Hardware-dependent procedures

Microphone capture, speaker contention, wake-word latency, model memory/latency/thermal behavior, real telemetry freshness, and the extension's behavior on the target Raspberry Pi 5 are **unverified**. Do not select or install a provider based on the mocks or test results.
