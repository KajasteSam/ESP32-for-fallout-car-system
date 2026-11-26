# ADR-0002: Local provider boundary

| Project | ESP32-for-fallout-car-system |
|---|---|
| ADR | 0002 |
| Status | Accepted; local adapters implemented for selected protocols |

## Context

The voice assistant is required to operate without external network access. Wake-word detection, speech recognition, language-model inference, and speech synthesis must be replaceable independently. Raspberry Pi hardware and provider suitability have not been evaluated, so adapter availability does not establish that a specific model or audio setup is suitable.

## Decision

Define separate protocols for wake-word detection, STT, intent interpretation, LLM responses, and TTS. Inject providers into `LocalAssistant`. Keep mocks available for deterministic tests. Implement local adapters for llama.cpp, whisper.cpp, Piper, and optional `espeak-ng`; the llama.cpp adapter is restricted to HTTP localhost/loopback endpoints and does not use proxies or redirects. Keep fallback explicit and disabled by default. Do not add a cloud client, model download, or external runtime dependency to the extension.

The included adapters do not download models or make external service calls. The llama.cpp adapter may make HTTP requests to the configured loopback server. Offline-only execution remains a provider-selection and integration constraint for arbitrary future injected providers; the protocols themselves cannot prevent one from opening a network connection.

## Alternatives considered

- Bind the assistant to a particular STT/LLM/TTS package: rejected because target hardware, runtime costs, and offline model availability have not been established.
- Use a hosted AI service: rejected because it violates the local-only requirement.
- Implement all providers inside one class: rejected because replacing or testing one stage independently would be harder.

## Consequences

Providers can be replaced independently, and tests need no microphone or model files. The application owner must supply local executables/models, provide audio input to the Whisper callback, implement wake-word/audio capture, evaluate the hardware, and lifecycle-manage providers. No performance or Pi 5 compatibility claim follows from the interfaces.

## Implementation status

Provider protocols, test mocks, and adapters for llama.cpp, whisper.cpp, Piper, and optional espeak-ng are implemented. The Whisper adapter receives audio from an injected callback; wake-word detection and audio capture are not included. External executables, models, Piper voice configuration, and audio player compatibility have not been verified on target hardware. Offline behavior is not enforced for arbitrary provider implementations.

Related: [local AI and privacy](../concepts/local-ai-and-privacy.md), [provider guide](../how-to/adding-local-provider.md).
