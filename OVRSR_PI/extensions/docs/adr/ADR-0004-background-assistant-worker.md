# ADR-0004: Background assistant worker

| Project | ESP32-for-fallout-car-system |
|---|---|
| ADR | 0004 |
| Status | Accepted and implemented in the standalone extension |

## Context

Wake-word detection, STT, LLM inference, and TTS can take long enough to make a Pygame event loop unresponsive if invoked synchronously during event handling or rendering.

## Decision

Provide `AssistantWorker`, which processes transcript or listen requests on one daemon thread. It uses a bounded request queue and a thread-safe result queue. The caller submits work and polls `poll_results()` from its UI loop. The application owns worker startup and shutdown.

## Alternatives considered

- Invoke assistant methods directly in the event loop: rejected because provider latency would block UI processing.
- Use a process or asynchronous framework: not chosen for this standalone extension; a single thread and queues fit the present interface without an additional runtime dependency.

## Consequences

The UI can poll without blocking and correlate results by request ID. Shutdown waiting can be bounded by a timeout; pending requests are returned as `WorkerStopped`. An in-flight provider call cannot be cancelled and can outlive a timed-out stop request. There is no provider resource-close protocol. UI rendering and event handling must remain on the main Pygame thread.

## Implementation status

Implemented with lifecycle, queue-full, timeout-result, provider-error, result-delivery, bounded-shutdown, and pending-request cancellation tests. Main application startup, polling, error presentation, and shutdown have not been wired.

Related: [background processing](../concepts/background-processing.md), [manual integration](../how-to/manual-integration.md).
