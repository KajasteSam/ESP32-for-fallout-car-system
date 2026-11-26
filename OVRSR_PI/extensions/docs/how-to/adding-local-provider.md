# Local assistant providers

The assistant provider protocols live in [`contracts.py`](../../local_assistant/contracts.py). The standalone package includes local adapters for llama.cpp, whisper.cpp and Piper, along with the optional `EspeakTextToSpeech` adapter. It does not include wake-word detection or audio capture. The main application remains unchanged; the owner must connect these components manually if integration is later approved.

## Contracts and included adapters

| Protocol | Required method | Included implementation and contract |
|---|---|---|
| `WakeWordProvider` | `wait_for_activation(timeout=None) -> bool` | No production adapter. Honor finite timeouts so worker shutdown and polling remain bounded. |
| `SpeechToTextProvider` | `transcribe() -> str` | `WhisperCppSpeechToText`: calls a local whisper.cpp executable/model. Audio comes from an injected zero-argument callback returning bytes or a local path; there is no microphone assumption. |
| `IntentInterpreter` | `interpret(user_text) -> Intent` | `KeywordIntentInterpreter`: routes supported vehicle-data requests to read-only tools, exact non-engine control requests to pending actions, exact allowlisted ordinary conversation to chat, and other requests to an unverified response. |
| `LanguageModelProvider` | `respond(user_text) -> str` | `LocalLlamaCppProvider`: sends only an allowlisted general-conversation message to a local OpenAI-compatible chat-completions endpoint. It has no database, tool-call, or hardware-control access. |
| `TextToSpeechProvider` | `speak(text, *, provenance, verified) -> None` | `PiperTextToSpeech` or `EspeakTextToSpeech`. The contract carries provenance and verification, not `AssistantTurn.source`. |
| `TelemetryProvider` | `get_current_telemetry()` and `get_recent_diagnostics()` | No live adapter. Return `DataSnapshot` with explicit status/source/data/timestamp. Mark simulated values with `simulated=True`. |
| `MaintenanceHistoryProvider` | `source`, `list_records(limit=100, offset=0, newest_first=True)`, `get_last_record()` | A read-only adapter or `MaintenanceStore`. The LLM does not receive the store or database connection. |

TTS prefixes spoken output to convey provenance and verification. Do not remove those cues or treat general LLM text as verified vehicle information. The application's own presentation can also display `AssistantTurn.source`.

Control requests are exact allowlisted intents, not LLM tool calls. The assistant returns `AssistantTurn.control_action` as pending and does not execute it on the worker thread. The application must dispatch it through `ovrsr.controls.apply_assistant_control` on the Pygame thread; this changes local UI state only. Engine control and direct hardware communication are not supported.

## Configuration and local requirements

The immutable configuration classes are exported from `extensions.local_assistant` when used from the `OVRSR_PI` project directory: `LlamaCppConfig`, `WhisperCppConfig`, `PiperTTSConfig`, and `TTSFallbackConfig`. They are regular Python objects, not a settings-file loader. There are no secrets or cloud credentials, and the adapters do not download local software/models.

- **llama.cpp:** Provide a separately running server exposing the OpenAI-compatible `/v1/chat/completions` response shape. `endpoint_url` defaults to `http://127.0.0.1:8080/v1/chat/completions`; only HTTP with `localhost` or a loopback IP is accepted. `model`, `timeout_seconds`, `max_tokens`, `temperature`, and `top_p` are configurable. Proxies and redirects are disabled. The adapter has no cloud fallback.
- **whisper.cpp:** Provide `model_path`; `executable` defaults to `whisper-cli`. Configure `timeout_seconds`, language (`"auto"` by default), optional thread count, byte-input `audio_suffix` (default `.wav`), and `max_audio_bytes`. The executable and model are checked on adapter construction. Byte WAV input receives a basic container-header check. Supported file suffixes are checked, but audio codec support depends on the local whisper.cpp build.
- **Piper:** Provide `model_path` to a local `.onnx` voice model and its adjacent `.onnx.json` configuration. `executable` defaults to `piper`, `player_executable` defaults to `aplay`, and `timeout_seconds` applies to synthesis and playback. The executable, voice model and companion JSON file are checked on construction.
- **espeak-ng fallback:** `with_espeak_fallback(primary, enabled=True, executable=..., runner=...)` explicitly enables it. The default is disabled. This fallback applies only to TTS, not STT or LLM, and it preserves the same `provenance` and `verified` arguments. Do not enable it unless the owner has selected and tested that behavior.

Example construction (the path values must come from owner-managed settings; these adapters do not define a global configuration file):

```python
from extensions.local_assistant import (
    LlamaCppConfig,
    LocalLlamaCppProvider,
    PiperTTSConfig,
    PiperTextToSpeech,
    WhisperCppConfig,
    WhisperCppSpeechToText,
)

llm = LocalLlamaCppProvider(
    LlamaCppConfig(
        endpoint_url="http://127.0.0.1:8080/v1/chat/completions",
        model=llama_model_name,
        timeout_seconds=30,
    )
)
stt = WhisperCppSpeechToText(
    WhisperCppConfig(model_path=whisper_model_path),
    audio_source=audio_source,  # Callable returning bytes or a local audio path.
)
tts = PiperTextToSpeech(
    PiperTTSConfig(model_path=piper_voice_path),
)
```

Constructing the Whisper/Piper adapters validates local executable/model-file presence. The llama.cpp adapter validates its URL and settings but does not contact the server until `respond()`; it cannot tell at construction time whether the server or requested model is available. No adapter acquires a microphone or proves that models/audio devices work on target hardware.

## Example local software commands (untested)

The following are **illustrative, unverified examples**, not tested installation instructions. CLI names and options may differ across releases and operating systems; check the locally selected upstream version. Software/model provisioning can require separate downloads, but runtime use of these adapters does not require external network access. For offline setup, provision source/binaries, model/voice files, and any package wheels separately.

Build and launch llama.cpp server (example; not executed here):

```sh
cmake -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --target llama-server
./build/bin/llama-server -m "$MODEL_PATH" --host 127.0.0.1 --port 8080
```

Run whisper.cpp against an existing local model and audio file (example; not executed here):

```sh
./build/bin/whisper-cli -m "$WHISPER_MODEL" -f "$AUDIO_FILE" -otxt -of "$OUTPUT_PREFIX"
```

Provision Piper from a pre-downloaded wheel directory and synthesize/play a local voice (examples; not executed here; the voice `.onnx` and `.onnx.json` files must already exist):

```sh
python -m pip install --no-index --find-links "$WHEEL_DIRECTORY" piper-tts
printf '%s\n' 'Local speech check' | piper --model "$PIPER_VOICE" --output_file "$OUTPUT_WAV"
aplay "$OUTPUT_WAV"
```

No command above verifies Raspberry Pi 5 compatibility. `aplay` is only a default executable name; audio-player availability and device configuration are system-specific. No microphone, speaker, latency, memory, or thermal test has been performed.

## Provider lifecycle, errors, and safety

`LocalAssistant.listen_once()` and `handle_transcript()` perform blocking work. Use [`AssistantWorker`](../../local_assistant/worker.py) from an application-owned lifecycle: start it outside UI event handling, submit from events, poll results from the UI loop, and stop with a finite timeout outside the loop. The worker cannot cancel a provider call already in progress. Adapters currently own no long-lived capture/model process; llama.cpp server lifetime remains the caller's responsibility.

Configuration and initialization errors use `ProviderConfigurationError` and `ProviderInitializationError`. Runtime failures are surfaced as `ProviderUnavailableError`, `ProviderTimeoutError`, `ProviderExecutionError`, or `ProviderResponseError`; do not turn them into successful-looking data or send failures back through the LLM. Malformed tool responses become explicit unverified results.

The LLM adapter is loopback-only, one-shot, and has no tool interface. Vehicle facts must come from the read-only toolset or be reported unavailable. The extension protocols cannot enforce local behavior for arbitrary future injected providers, so inspect their code and dependencies before selecting them.

## Local test and extension development

From `OVRSR_PI`, run:

```sh
python -m unittest discover -s extensions/local_assistant/tests -t extensions -v
```

The provider tests use temporary files and mocked HTTP/subprocess calls; they do not require installed AI executables, models, audio hardware, or network access. Add focused coverage for configuration validation, successful and malformed responses, timeouts, process failures, temporary-file cleanup, fallback opt-in, and provenance. Run the broader extension test commands in the [runbook](../RUNBOOK.md).

See [local AI and privacy](../concepts/local-ai-and-privacy.md), [voice pipeline](../concepts/voice-assistant-pipeline.md), [manual integration](manual-integration.md), and [running tests](run-and-test.md).
