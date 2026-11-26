# Standalone extensions overview

## Purpose and scope

`OVRSR_PI/extensions/` contains four independently testable Python components:

- [`local_assistant/`](../local_assistant/README.md) provides provider contracts, conservative intent routing, a read-only vehicle-data toolset, response provenance, and a background worker.
- [`maintenance_history/`](../maintenance_history/README.md) provides SQLite-backed maintenance history, independent odometer history, and standalone Pygame page controllers/renderers.
- [`telemetry_quality/`](../telemetry_quality/README.md) provides immutable per-measurement quality/provenance values and read-only snapshots for future consumers.
- [`diagnostic_history/`](../diagnostic_history/README.md) records diagnostic event occurrences and append-only lifecycle history in separate SQLite tables.

**These extensions are standalone and are not integrated into the main Overseer application.** They do not change the dashboard, application routing, ESP32 firmware, or communication protocols. Future integration is a manual project-owner task; see [Manual integration guide](how-to/manual-integration.md).

## Relationship to the Overseer architecture

The project architecture describes the Raspberry Pi as the coordinator for vehicle telemetry and the user interface. The inspected Pi application currently uses simulated values and has no live telemetry-provider interface in its application code. The extensions therefore define boundaries for future adapters but do not claim that sensor or diagnostic data is currently available.

None of these extensions imports ESP32 code or acquires telemetry. A future telemetry/diagnostic adapter may use the standalone quality or event models, then connect through the application's established communication layer. The assistant still consumes its existing `DataSnapshot` provider contract; adapting per-measurement quality or diagnostic history to those tools is a manual integration decision.

## Components and boundaries

| Component | Responsibility | Current status |
|---|---|---|
| `TelemetryMeasurement` / `TelemetrySnapshot` | Validate and expose typed values, provenance, freshness, explicit quality, and expected-but-missing measurements. | Implemented as a standalone read-only model; no sensor acquisition or consumer integration. |
| `DiagnosticEventStore` | Persist reported diagnostic occurrences and append-only lifecycle transitions; expose read-only queries. | Implemented with separate event/lifecycle tables in the shared extension SQLite file; no fault detection or source integration. |
| `LocalAssistant` | Routes a transcript to an allowlisted read-only tool, a pending non-engine control action, an explicit unverified response, or a narrowly allowlisted general-conversation LLM path; preserves provenance and hands the response to TTS. | Implemented with injected providers and a second fail-closed routing guard. Control actions are executed only by application code on the Pygame thread. |
| `KeywordIntentInterpreter` | Recognizes supported vehicle-data questions, exact non-engine control requests, and exact allowlisted general-conversation requests. | Implemented as conservative keyword/pattern routing; it is not a general natural-language safety classifier. |
| `ReadOnlyToolset` | Exposes telemetry, diagnostics, maintenance-history, and latest-maintenance read operations with output schemas and validation. | Implemented; provider interfaces exist, but no live telemetry/diagnostics adapter is included. The odometer is not an assistant tool. |
| `AssistantWorker` | Runs listen/transcript processing away from the caller's UI thread and makes results pollable. | Implemented; the queue is bounded, shutdown waiting has a timeout, pending requests are returned as stopped, and an in-flight provider call cannot be cancelled. |
| Voice providers | Wake-word, STT, LLM, and TTS implementations behind protocols. | Local adapters for llama.cpp, whisper.cpp, Piper, and optional espeak-ng are implemented. Wake-word detection and microphone capture are not included. The adapters require locally provisioned software/models and have not been hardware-tested. |
| `MaintenanceStore` | Validates and persists maintenance records and provides CRUD operations. | Implemented using SQLite. |
| `OdometerStore` | Stores independent mileage readings and append-only correction history. | Implemented using SQLite; no automatic telemetry ingestion is included. |
| Pygame UI components | Present maintenance and odometer data, collect edits, and request confirmation for deletion/correction. | Implemented as standalone components; tests mock Pygame. They are not wired into the main application. |

The assistant provider boundary is documented in [ADR-0002](adr/ADR-0002-local-provider-boundary.md); telemetry model semantics and assistant compatibility are described in the [telemetry quality README](../telemetry_quality/README.md).

## Data flow

```mermaid
flowchart LR
    UI["Application Pygame loop (future integration)"] -->|"submit request"| W["AssistantWorker"]
    W --> A["LocalAssistant"]
    A -->|"listen path"| WW["Wake-word provider"]
    WW --> STT["STT provider"]
    STT --> A
    A --> I["Intent interpreter"]
    I -->|"vehicle question"| T["ReadOnlyToolset"]
    T --> TP["Telemetry/diagnostics provider"]
    T --> MP["Maintenance history provider"]
    I -->|"allowlisted general conversation"| LLM["Local LLM provider"]
    I -->|"unsupported/uncertain"| U["Unverified response"]
    T --> A
    LLM --> A
    U --> A
    A --> TTS["TTS provider"]
    A -->|"pollable result"| W
    W -->|"poll results on UI thread"| UI
```

Only the selected read-only tool path receives vehicle-data provider results. The LLM path accepts only exact allowlisted ordinary conversation requests; arbitrary factual questions and technical explanations fail closed. The LLM is not given database connections, tool invocation access, or hardware-control methods. Its included llama.cpp adapter can communicate only with a configured localhost/loopback HTTP endpoint. `AssistantTurn` distinguishes sensor/diagnostic data, maintenance-database data, general LLM text, and unverified responses. TTS currently receives `provenance` and `verified`; it does **not** receive `AssistantTurn.source`.

Maintenance and odometer persistence share the extension's configurable SQLite file, while using separate tables and stores:

```mermaid
flowchart TB
    MUI["MaintenanceHistoryUI"] --> MS["MaintenanceStore"]
    OUI["OdometerHistoryUI"] --> OS["OdometerStore"]
    MS --> DB["VehicleHistoryDatabase"]
    OS --> DB
    DB --> VH["vehicle_history"]
    DB --> OR["odometer_readings"]
    OR --> OC["odometer_corrections"]
    R["ReadOnlyToolset maintenance adapter"] -. "read-only methods" .-> MS
```

The toolset does not expose odometer operations. Adding a maintenance record does not create an odometer entry, and adding an odometer entry does not create a maintenance record.

## Dependencies and runtime constraints

- Provider protocols, configuration, local adapter coordination, data validation, SQLite persistence, and worker coordination use the Python standard library. Local provider executables and models are external, locally provisioned requirements.
- The standalone Pygame page controllers/renderers need Pygame when handling Pygame events or drawing. Extension UI tests use mocked Pygame; they do not prove compatibility with a particular display or hardware setup.
- llama.cpp uses a synchronous HTTP request to the configured loopback endpoint. whisper.cpp, Piper, espeak-ng, and Piper's configured audio player are synchronous subprocess calls; the assistant worker is the intended integration path.
- No extension dependency manifest was found. The extension does not install models or Python packages at runtime.
- The actual Pi 5 memory, audio devices, latency, thermal behavior, and suitability of any local model have not been evaluated here.

See [Adding a local provider](how-to/adding-local-provider.md) and [the runbook](RUNBOOK.md) before selecting runtime providers.

## Implemented, mocked, incomplete, and planned

**Implemented:** maintenance CRUD and validation; schema initialization and transactional preservation migration; independent odometer readings and correction audit entries; newest-first maintenance/odometer pages with access to older pages; scrollable forms and confirmation dialogs; read-only odometer correction audit UI; assistant routing, tool output validation, provenance, explicit simulation rejection, and worker result delivery.

**Mocked:** wake-word, STT, TTS, LLM, telemetry, diagnostics, and maintenance-history test providers. Mocks do not supply invented default vehicle readings.

**Incomplete:** wake-word detection and microphone/audio capture; a real telemetry/diagnostics adapter; main-application navigation and worker lifecycle wiring; hardware validation and confirmation of local executable CLI compatibility. The offline-only requirement remains an integration constraint for arbitrary injected providers; the included llama.cpp adapter itself is restricted to loopback HTTP.

**Planned, not implemented:** ESP32 telemetry integration, automatic odometer readings, service interval logic, and any AI access to odometer data.

## Limitations and trust boundaries

- Maintenance store and UI pages expose newer records first; older records are accessible through offsets and `Page Up`/`Page Down`. The assistant read-only tool intentionally requests a bounded newest page; it is not a full-history export.
- Maintenance date-only values are accepted and retain unknown-time semantics. New or edited timezone-aware date-times are normalized to UTC, while an unchanged timestamp string on an edit is preserved. Sorting uses parsed instants for timestamps; date-only entries use a deterministic date key and do not gain a stored time.
- Telemetry/diagnostics are only rejected as simulated when an adapter sets `DataSnapshot.simulated=True`. The extension cannot independently verify a provider's claim that data is measured. The inspected app has no live telemetry provider, and its simulation values must not be used as live data.
- `TextToSpeechProvider.speak()` receives `provenance` and `verified`, not `AssistantTurn.source`. The application can present `source` separately.
- `get_recent_diagnostics` currently uses the assistant's `sensor_data` provenance category. It is provider-reported diagnostic data, not a maintenance-database record.
- Worker shutdown is bounded only when its caller supplies/uses a finite timeout. The worker cannot cancel a provider call already in progress; pending requests are returned with a `WorkerStopped` error.

These are implementation facts, not proposed fixes. No application changes are part of this documentation set.

## Documentation map

- [Runbook](RUNBOOK.md)
- [How-to guides](how-to/)
- [Concepts](concepts/)
- [Architecture decision records](adr/)
