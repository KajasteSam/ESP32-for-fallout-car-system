# Manual integration guide

This guide describes future work for the project owner. **It does not integrate the extensions, and the current application has no assistant, maintenance, or odometer extension route.**

## Current application touchpoints

| Existing file | Potential manual change | Current state / caution |
|---|---|---|
| [`dashboard.py`](../../../dashboard.py) | Compose stores/providers/assistant/worker; start the worker; poll results in the event loop; route page events/drawing; stop the worker during shutdown. | Owns Pygame initialization and the main loop. The loop currently has no extension lifecycle or teardown `finally` block. |
| [`ovrsr/controls.py`](../../../ovrsr/controls.py) | Dispatch pending assistant control actions on the Pygame thread. | `apply_assistant_control(state, action)` handles allowlisted light/trailer/night-mode actions and updates local UI state; it has no hardware communication. |
| [`ovrsr/ui.py`](../../../ovrsr/ui.py) | Add a page route only if the owner chooses to render extension pages through the current dashboard; map fonts and surfaces. | Current fonts are `big`, `med`, `small`, `tiny`; extension renderers expect `title`, `body`, and `small`. Use an explicit mapping. |
| [`ovrsr/audio.py`](../../../ovrsr/audio.py) | Coordinate TTS ownership if the existing voice path and extension TTS are both used. | Existing audio launches `espeak-ng` with `Popen`; extension TTS uses a synchronous subprocess. Concurrent speech may overlap or contend for audio. |
| [`ovrsr/state.py`](../../../ovrsr/state.py), [`ovrsr/simulation.py`](../../../ovrsr/simulation.py) | No change is required to use the standalone components. A new measured-data adapter must be designed separately if telemetry becomes available. | State readings are simulation/UI state; `simulation.py` changes values randomly. Do not expose them as measured vehicle data. |
| [`start_ovrsr.sh`](../../../start_ovrsr.sh) | Optional environment setup only if the owner chooses to configure a database/provider path there. | Activates the application's virtual environment and starts `dashboard.py`; it does not initialize extension services. |

The [system architecture](../../../../Docs/architecture/system-overview.md) describes the Pi's intended role in receiving Engine/Body ESP32 data. The inspected runnable Pi modules provide simulation but no live telemetry provider/adapter. Identify the actual communication implementation before designing an adapter; do not introduce a direct ESP32 dependency into the assistant.

## Minimal integration sequence

1. **Evaluate providers and hardware.** Confirm the Pi 5 memory configuration, audio devices, local software/model installation, offline operation, latency, and thermal behavior. Standalone adapters for llama.cpp, whisper.cpp, Piper, and espeak-ng are available; wake-word detection and microphone capture are not included. Adapter interfaces do not establish target-hardware compatibility.
2. **Choose the database path.** Create one application-owned local path and pass it to `MaintenanceStore`, `OdometerStore`, and `DiagnosticEventStore` when these records should share the extension database. Back up existing history before first initialization if the path contains a legacy database. New diagnostic events use distinct tables; existing diagnostic rows in `vehicle_history` remain legacy records and are not converted.
3. **Implement adapters.** Build telemetry and diagnostic-event providers over the existing vehicle communication layer, if one is present and verified. The standalone [telemetry quality model](../../telemetry_quality/README.md) can retain per-measurement units, timestamps, quality, and missing values; it does not acquire data. The [diagnostic history component](../../diagnostic_history/README.md) records events reported by a trusted source but does not detect faults. The assistant's current `DataSnapshot` contract is coarser, so do not mark a mixed-quality collection as available. Return canonical keys, source, timezone-aware observation time, and explicit unavailable/stale states. Configure the included local STT/LLM/TTS adapters as appropriate, provide audio to `WhisperCppSpeechToText` through its injected callback, and implement local wake-word detection/capture separately. See [local provider setup](adding-local-provider.md) for provider contracts, configuration models, software/model requirements, and untested command examples.
4. **Keep event access read-only for consumers.** Give future UI/assistant components `DiagnosticEventStore.read_only()` for event queries. Route acknowledgement and resolution only through an explicit owner-controlled UI action; do not expose event mutations, deletion, or database access to the assistant.
5. **Compose the assistant.** Construct `ReadOnlyToolset`, `LocalAssistant`, and `AssistantWorker` in the application-owned lifecycle. Give the LLM provider only allowlisted general-conversation requests; do not expose tool invocations, database connections, or controls to it.
6. **Start and route UI work.** Start the worker after Pygame initialization and before accepting assistant requests. Submit requests from events; poll `poll_results()` once per frame without waiting. For a returned `AssistantTurn.control_action`, call `apply_assistant_control(state, action)` from the Pygame thread and present its confirmation. Route extension page events only while that page is active. Render the page with a `title`/`body`/`small` font mapping.
7. **Present results and errors.** Display `AssistantTurn.text` together with its provenance and verification state. Surface worker failures as processing errors; never ask the LLM to fill in missing or invalid data. No wake-word result (`turn is None`, no error) is distinct from a provider failure.
8. **Shut down cleanly.** Stop accepting new requests, signal `worker.stop()`, and join with a finite timeout outside the event loop. Provider calls cannot be cancelled by this worker. Coordinate audio and release resources owned by any concrete provider.
9. **Verify the integration.** Add application-level tests for routing, no-wake behavior, error display, worker shutdown, database migration, page switching, font mapping, telemetry freshness, and audio contention. Keep the existing extension suites passing.

The worker's expected contract is documented in the [assistant README](../../local_assistant/README.md) and [background-processing concept](../concepts/background-processing.md). Store/UI APIs are described in [maintenance history](maintenance-history.md) and [odometer history](odometer-history.md).

## Event loop and screen details

The existing dashboard uses a 30 FPS loop. Do not invoke wake-word detection, STT, LLM inference, or TTS from event handlers or rendering. Use:

```text
UI event -> worker.submit_listen()/submit_transcript()
Pygame frame -> worker.poll_results() -> update presentation state
Render frame -> draw active page/assistant response
Shutdown -> worker.stop(), then bounded join outside frame handling
```

Maintenance UI currently binds `N` new, `E` edit, `D` delete; odometer binds `N` new, `C` correction. Existing app controls already use some of these keys. Do not dispatch the same event to both application controls and an extension page.

Store calls from maintenance/odometer page controllers are synchronous. SQLite uses a five-second busy timeout; consider this when deciding whether to call page operations directly from the UI thread or wrap future persistence work. The current components do not define an asynchronous store worker.

## Existing files versus possible new files

The minimal route can be implemented by the owner in the existing dashboard/control/UI touchpoints above. If keeping `dashboard.py` small is preferred, the owner may add an application-owned composition module for extension services. A real telemetry adapter and concrete local providers may also require new application-owned modules. These are possible designs, not existing files or files created by this task.

No extension-specific `requirements.txt` or `pyproject.toml` was found under the repository. Pygame is already imported by the application; the extension's local adapters use subprocesses and the Python standard library. The project owner must provision compatible local executables, model/voice files, and an audio player; the example setup commands in the provider guide are untested and are not an application installation procedure.

## Unresolved decisions and risks

- Which live telemetry/diagnostic interface is the source of truth, and how does it report freshness, units, and failure?
- Which local microphone/audio-capture and wake-word implementations fit the target Pi hardware and remain offline, and which versions/models of the included STT/LLM/TTS adapters are suitable?
- Who owns audio capture and speech output, given the existing `espeak-ng` path?
- What database path, backup retention, migration timing, permissions, and restore procedure will the application use?
- How should extension pages fit the current navigation and keyboard layout?
- What policy handles a provider that fails to return and cannot be cancelled?
- How will the application display `source` in addition to the provenance category? TTS currently receives only `provenance` and `verified`.

Do not infer any answer from the current simulated state or test mocks.
