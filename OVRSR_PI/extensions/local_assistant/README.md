# Standalone local assistant

This package is isolated from the existing dashboard. Providers are injected; the included llama.cpp adapter communicates only with a configured localhost/loopback HTTP endpoint. The package does not call external network services, expose database access to the LLM, or give the LLM control APIs.

## Routing, tools, and provenance

- `KeywordIntentInterpreter` routes recognized maintenance questions to the maintenance tools, sensor questions to telemetry, and diagnostic questions to the diagnostics tool.
- The local LLM is limited to an exact allowlist of ordinary conversation requests: greetings, thanks, farewells, and help/capability questions. Supported examples include “hello”, “how are you?”, and “what can you do?”.
- Exact non-engine control requests are classified separately from chat and tools. Supported actions cover the light bar, work lights, trailer mode, night operations, and cycling cabin-light colors. Examples include “turn on the light bar”, “työvalot pois”, “enable trailer mode”, “yötoiminnot päälle”, and “cycle cabin lights”.
- A recognized control request produces an `AssistantTurn.control_action`; it does not execute in the assistant or worker thread. The application must dispatch the action to `ovrsr.controls.apply_assistant_control` on the Pygame main thread, then present the returned confirmation. Engine control and ambiguous commands are rejected.
- Vehicle-system explanations, arbitrary factual questions, maintenance/diagnostic questions without a matching read-only tool, and ambiguous or unrecognized requests return an unverified response instead of reaching the LLM. Ask a supported vehicle-data question, or rephrase as one of the allowlisted conversation requests.
- This is conservative keyword/pattern routing, not a complete natural-language safety classifier. A request outside the allowlist may be rejected even when it is harmless; do not broaden the LLM route without adding explicit routing rules and regression tests.
- The LLM only receives exact allowlisted general-conversation requests. It is not given database connections, vehicle-control APIs, or tool invocation access. The deterministic control-action allowlist is separate from LLM chat and does not provide direct hardware communication.
- Tool results carry a per-tool schema, status, provenance, source, timestamp, and data. Sensor readings and maintenance records are validated before being returned. Stale, unavailable, missing, or invalid results produce an explicit “cannot verify” response.
- Maintenance records support timezone-aware ISO date-times, date-only values with unknown time, and optional mileage. The assistant does not infer a time or mileage.
- Sensor adapters must translate application telemetry into the documented canonical keys: `engine_state`, `rpm`, `engine_temperature_c`, `coolant_temperature_c`, `oil_temperature_c`, `battery_voltage_v`, and `speed_kmh`. Unknown keys and out-of-range values are rejected.
- `DataSnapshot.simulated=True` makes telemetry/diagnostics unavailable for verification. Adapters must set this marker for simulated data; the toolset cannot independently establish whether a provider's claim of measured data is truthful.
- `AssistantTurn` keeps source, provenance, verification state, and any pending control action. The TTS provider receives only `provenance` and `verified`; `source` remains available to the application. `EspeakTextToSpeech` prefixes speech to distinguish measured sensor data, database records, general AI information, unverified responses, and pending control requests.
- The maintenance provider contract supports `list_records(limit, offset=0, newest_first=True)`. The toolset requests the newest page and orders its returned records chronologically for response formatting.
- Mocks identify themselves as `mock`; test fixtures use `test_fixture`. They do not invent default readings or maintenance records.

## Worker and Pygame integration contract

`LocalAssistant.listen_once()` and `handle_transcript()` perform blocking provider work. Do not call them in Pygame rendering or event handlers. Start an `AssistantWorker` and submit requests; poll `worker.poll_results()` from the normal event loop, which does not wait:

```python
worker = AssistantWorker(assistant)
worker.start()

# From a UI event, queue work; do not call listen_once() here.
request_id = worker.submit_listen()
# Or submit an already captured transcript:
# request_id = worker.submit_transcript(transcript)

# Once per frame, poll without blocking:
for result in worker.poll_results():
    if result.error_type:
        # Display as unverified; do not send provider errors to the LLM.
        show_status("I cannot verify that information.")
    elif result.turn is not None:
        if result.turn.control_action is not None:
            from ovrsr.controls import apply_assistant_control
            confirmation = apply_assistant_control(state, result.turn.control_action)
            show_status(confirmation)
        show_assistant_turn(result.turn)
    elif result.operation == "listen":
        # No wake word was heard; queue another bounded listen operation if desired.
        worker.submit_listen()
```

The wake-word provider must honor the finite timeout passed by the worker. STT, LLM, and TTS run on the worker thread, so slow providers do not block Pygame. Apply `control_action` only after polling on the Pygame thread; control requests are pending, not completed, when the assistant returns them. `worker.stop(wait=True, timeout=...)` is bounded and returns `False` if an in-flight provider call has not finished. Requests still pending when shutdown begins are delivered as `WorkerStopped` results; the in-flight provider call itself cannot be cancelled. Call shutdown outside the event loop and surface `error_type` results as unverified failures rather than silently dropping them or asking the LLM to fill in missing data.

Only the application owns creation and teardown of the worker. This extension does not alter dashboard routing or startup.

## Included local providers and offline requirements

The provider protocols cover wake-word detection, STT, intent interpretation, LLM responses, and TTS. Local adapters are included for llama.cpp's OpenAI-compatible chat-completions endpoint, whisper.cpp, Piper, and espeak-ng. A wake-word adapter and microphone/audio-capture implementation are not included. The Whisper adapter accepts audio from an injected zero-argument callback; it does not select or open a microphone.

`LocalLlamaCppProvider` only accepts HTTP URLs whose host is `localhost` or a loopback IP. It disables environment proxies and rejects redirects; there is no cloud fallback. `WhisperCppSpeechToText` invokes a local whisper.cpp executable and model. `PiperTextToSpeech` invokes a local Piper executable and voice model, then a configured local audio player (default executable name `aplay`). Piper requires the adjacent voice `.onnx.json` file. No adapter downloads software, voices, or models.

`EspeakTextToSpeech` remains available. `with_espeak_fallback(...)` only uses it when explicitly constructed with `enabled=True`; fallback is disabled by default. LLM and STT failures do not fall back to another provider.

Use the immutable configuration models `LlamaCppConfig`, `WhisperCppConfig`, and `PiperTTSConfig`. Whisper/Piper executable and model files are checked when their adapters are constructed; the llama.cpp adapter validates its loopback URL and settings but cannot determine whether the server is running or has loaded the requested model. See [local provider setup and configuration](../docs/how-to/adding-local-provider.md) for options, example usage, local software requirements, and clearly unverified installation/start commands.

The adapters and tests use Python standard-library modules only; no dependency manifest is modified. The local executables, model/voice files, audio player, and a separately started llama.cpp server must be provisioned by the project owner. Actual CLI-version compatibility, target audio devices, Pi 5 performance, memory use, latency, and thermal behavior have not been tested.

## Independent tests

From `OVRSR_PI`, run:

```sh
python -m unittest discover -s extensions/local_assistant/tests -t extensions -v
```

Tests use mocks; no microphone, model files, database, or network access is required.

## Manual integration

1. Select and configure the included local providers where appropriate; implement an on-device wake-word provider and audio-capture callback as needed, and make wake-word waits respect their timeout.
2. Connect telemetry/diagnostics through a read-only adapter for the eventual event source. Existing repository telemetry is simulated and must not be presented as measured vehicle data.
3. Pass `MaintenanceStore` or a narrow read-only adapter as the maintenance provider. Do not pass SQLite connections or CRUD methods to the language model.
4. Construct the assistant and worker in the application-owned lifecycle. Submit work from events, poll results from the Pygame loop, and show `AssistantTurn.provenance`/`verified` along with the text. If `control_action` is present, execute it through `ovrsr.controls.apply_assistant_control` on the Pygame thread and show the returned confirmation. This currently changes the app's local UI state only; it is not a hardware adapter.
5. On provider errors, display an unverified response; never ask the LLM to infer missing sensor values or maintenance history.
6. Add routes, event handling, and shutdown wiring to the main application manually. This package does not modify existing application files or ESP32 protocols.

Before selecting or installing local software/models, confirm the exact Pi 5 RAM and audio hardware and benchmark the chosen model for memory use, response latency, and thermal stability with the dashboard running. No hardware compatibility or acceptable performance is claimed.
