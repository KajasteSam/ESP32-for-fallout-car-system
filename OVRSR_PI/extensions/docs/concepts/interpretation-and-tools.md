# Interpretation, tools, and safety boundaries

The assistant separates *understanding what kind of request was made* from *accessing application data*. `KeywordIntentInterpreter` returns one of three intent types:

- `chat`: the request exactly matches an allowlisted ordinary conversation phrase and may be sent to the local LLM.
- `tool`: the request is recognized as supported telemetry, diagnostics, or maintenance-history data and names an allowlisted read-only tool.
- `control`: the request exactly matches an allowlisted non-engine control command and returns a pending action for the application to execute on its main thread.
- `unverified`: the request is ambiguous, unsupported, or potentially vehicle-specific and cannot be answered from supported data.

Only exact allowlisted ordinary conversation requests—greetings, thanks, farewells, and help/capability questions—may use the local LLM. Arbitrary factual questions and technical explanations, including questions about vehicle systems, are not treated as safe chat. Control requests are separate: only exact light-bar, work-light, trailer-mode, night-operations, and cabin-light-cycle commands become pending actions. Engine commands and ambiguous control requests fail closed.

This is a conservative keyword/pattern policy, not a complete natural-language safety classifier. Harmless requests outside the explicit allowlist may be rejected, and unusual phrasing may not be recognized as vehicle-related. A final assistant guard independently checks both LLM chat requests and control-action text against their exact allowlists.

The LLM does not select or invoke tools or controls. `ReadOnlyToolset` accepts only four no-argument tool names and validates provider result shapes, data fields, timestamps, status, and provenance. The toolset cannot write maintenance records, delete data, correct odometer entries, or issue hardware commands. It does not expose an SQLite connection. A control intent is only a typed request in `AssistantTurn`; the application must execute it on the Pygame main thread. `ovrsr.controls.apply_assistant_control` changes local UI state only and does not communicate with vehicle hardware.

Tool outputs distinguish available, stale, unavailable, and invalid data. The assistant preserves source category and verification through its turn; TTS uses provenance/verification cues. General model text is marked generated and unverified, not as measured or recorded fact. Missing or stale required data produces an explicit inability-to-verify response.

These are application-level allowlist boundaries, not process isolation. A future integration must not pass a database connection, write store, vehicle-control object, or unrestricted tool callback to the assistant.

See [ADR-0003](../adr/ADR-0003-read-only-assistant-boundary.md), [read-only tool guide](../how-to/read-only-assistant-tools.md), and [local provider boundary](local-ai-and-privacy.md).
