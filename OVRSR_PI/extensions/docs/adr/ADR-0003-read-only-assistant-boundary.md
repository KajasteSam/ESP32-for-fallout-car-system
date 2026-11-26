# ADR-0003: Separate interpretation from read-only operations

| Project | ESP32-for-fallout-car-system |
|---|---|
| ADR | 0003 |
| Status | Accepted and implemented in the standalone assistant |

## Context

Vehicle measurements and maintenance history must not be fabricated by a language model. The LLM must not directly control vehicle hardware, access SQLite, or perform destructive operations.

## Decision

Use an intent interpreter to route supported vehicle questions to an explicit `ReadOnlyToolset` allowlist. The allowlist contains telemetry, recent diagnostics, maintenance history, and latest maintenance record reads. Tool definitions accept no arguments and describe specific output schemas. The LLM receives only exact allowlisted ordinary conversation requests; it does not call tools or receive application controls. Unsupported, ambiguous, or unverifiable vehicle questions return an explicit unverified response. A separate exact allowlist can return pending non-engine control actions in `AssistantTurn`; only the application may execute them, on the Pygame main thread. No engine control or direct hardware API is exposed.

## Alternatives considered

- Allow the LLM to choose or invoke arbitrary functions: rejected because it expands the execution boundary and could make generated text control application operations.
- Answer vehicle questions directly from LLM output: rejected because it could present invented measurements or records as facts.
- Give the assistant database or hardware objects: rejected because these bypass explicit tool validation and read-only policy.

## Consequences

The tool boundary is small and auditable. Keyword/pattern routing is conservative rather than a general natural-language parser; unsupported questions may fail closed. The application must keep data-tool adapters read-only and dispatch pending control actions only through its explicit application-side handler.

## Implementation status

Implemented in `KeywordIntentInterpreter`, `ReadOnlyToolset`, and `LocalAssistant`; output validation and provenance are covered by tests. No live telemetry provider is included. Diagnostics are currently tagged with the `sensor_data` provenance category. The odometer stores have no assistant tool.

Related: [interpretation and tools](../concepts/interpretation-and-tools.md), [read-only tool guide](../how-to/read-only-assistant-tools.md).
