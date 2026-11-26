# ADR-0007: Standalone Pygame page components

| Project | ESP32-for-fallout-car-system |
|---|---|
| ADR | 0007 |
| Status | Accepted and implemented in the standalone extension |

## Context

The maintenance and odometer features need usable Pygame interfaces without changing the existing dashboard, navigation, controls, or state. UI components must not issue SQL directly.

## Decision

Keep Pygame event/controller classes separate from store classes and render functions. `MaintenanceHistoryUI` calls `MaintenanceStore`; `OdometerHistoryUI` calls `OdometerStore`. Renderer functions accept a surface, fonts, and records/readings, and do not access storage. Both list renderers wrap long content and clip it to a scrollable viewport. Deletion and correction are separate review/confirmation flows.

## Alternatives considered

- Modify the existing dashboard or route directly from the extension: rejected because integration is reserved for the project owner.
- Put SQL in the UI: rejected because it would couple rendering/input handling to persistence.
- Require the application to use these controllers: rejected; the renderer functions can be used with caller-owned event handling.

## Consequences

The extension can be tested independently with mocked Pygame modules. An integrating application must supply a surface and `title`, `body`, and `small` fonts, route events only while the page is active, and translate its font/navigation conventions. List pages support newest-first pagination; maintenance forms/deletion confirmations and odometer correction confirmations wrap and scroll; the odometer audit view is read-only and scrollable.

## Implementation status

Implemented as standalone controllers and renderers, with mocked Pygame rendering, scrolling, long-entry, pagination, audit display, and confirmation tests. No main-application route, navigation, or display integration is included.

Related: [manual integration](../how-to/manual-integration.md), [background processing](../concepts/background-processing.md).
