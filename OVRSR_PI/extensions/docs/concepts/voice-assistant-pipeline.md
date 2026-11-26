# Voice assistant processing pipeline

The assistant exposes a replaceable sequence of voice and interpretation stages. A `listen_once()` request waits for wake-word activation, transcribes one utterance, routes the transcript, produces a response, and passes the response to TTS. An application can alternatively submit a transcript directly, bypassing wake-word and STT.

```mermaid
sequenceDiagram
    participant UI as Pygame event loop
    participant W as AssistantWorker
    participant A as LocalAssistant
    participant V as Wake/STT providers
    participant I as Intent interpreter
    participant R as Read-only tools, local LLM, or control request
    participant T as TTS provider

    UI->>W: submit_listen() or submit_transcript()
    W->>A: process request (worker thread)
    opt listen request
        A->>V: wait_for_activation(finite timeout)
        V-->>A: activation / no activation
        A->>V: transcribe()
        V-->>A: transcript
    end
    A->>I: interpret(transcript)
    I-->>A: tool / chat / pending control / unverified
    A->>R: selected read-only tool OR allowlisted general chat
    R-->>A: validated result or generated text
    A->>T: speak(text, provenance, verified)
    A-->>W: AssistantTurn
    W-->>UI: pollable result
    opt pending control action
        UI->>UI: apply allowlisted action on Pygame thread
    end
```

The local assistant itself does not own microphone acquisition; the wake/STT implementations must provide that behavior. The worker runs synchronous provider calls away from the Pygame thread, and the UI polls for results without waiting.

`AssistantTurn` carries text, source, whether it was generated, provenance, verification, and optional tool details. The current TTS protocol receives only text, provenance, and verification. It cannot use the `source` string unless an application/provider-specific extension is made later.

Local adapters for llama.cpp, whisper.cpp, Piper, and optional espeak-ng are included. Wake-word detection and microphone/audio capture are not included; the Whisper adapter receives audio from an injected callback. Executables, models, Piper's companion voice configuration, the audio player, and llama.cpp server lifecycle remain locally provisioned or caller-owned. Their compatibility and performance on target hardware are unverified.

See [local provider setup](../how-to/adding-local-provider.md), [background processing](background-processing.md), [local AI and privacy](local-ai-and-privacy.md), and [ADR-0004](../adr/ADR-0004-background-assistant-worker.md).
