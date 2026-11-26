# ADR-0008: Append-only diagnostic event history

| Project | ESP32-for-fallout-car-system |
|---|---|
| ADR | 0008 |
| Status | Accepted and implemented in the standalone extension |

## Context

Future diagnostic sources may report repeated vehicle events that need an auditable lifecycle. Existing maintenance history can contain legacy rows labeled diagnostic, but those records do not model stable event identity, acknowledgement, resolution, or lifecycle history. A current measurement is also not itself an event occurrence.

## Decision

Store diagnostic occurrences in dedicated `diagnostic_events` and `diagnostic_event_lifecycle` tables using the existing `VehicleHistoryDatabase` connection/schema helper. Keep event details immutable and store lifecycle changes as append-only rows. Each event receives a unique UUID; diagnostic codes are indexed but not unique, so repeated occurrences are retained independently.

Create each event and its initial active lifecycle entry in one transaction. Permit `active -> acknowledged`, `active -> resolved`, and `acknowledged -> resolved`. Acknowledgement does not resolve an event; resolution is terminal. Use SQLite constraints/triggers and transactional store methods to preserve those invariants.

Expose a separate read-only reader facade for future assistant/UI query access. Do not provide acknowledgement, resolution, deletion, or edit operations through that facade. Keep events separate from telemetry measurements, maintenance entries, and odometer readings.

## Alternatives considered

- Reuse the legacy `vehicle_history` diagnostic rows: rejected because the old row shape has no event identity or lifecycle audit and represents a different record contract.
- Update event rows in place for acknowledgement/resolution: rejected because it would erase prior lifecycle state.
- Deduplicate by diagnostic code: rejected because repeated reports are distinct events.
- Create a second SQLite connection framework/database: rejected because the existing shared database helper already owns path, connection, transaction, and schema conventions.

## Consequences

Event creation and lifecycle changes are auditable and transaction-safe. The shared database gains separate event/lifecycle tables and a `diagnostic_history` schema-version row; legacy tables are not rewritten. Future callers must supply trustworthy event reports, select a database path, and manually integrate lifecycle actions and read-only consumers. The component does not detect faults or communicate with vehicle hardware.

## Implementation status

Implemented in `extensions/diagnostic_history/` and `maintenance_history/database.py`. Schema creation is additive and idempotent. Event data and lifecycle history are protected from ordinary updates/deletions by database triggers. Temporary-database tests cover event creation, lifecycle transitions, persistence, filtering, transaction rollback, and the read-only facade. No application or ESP32 integration has been performed.

Related: [diagnostic event history](../../diagnostic_history/README.md), [SQLite data ownership](../concepts/data-ownership-and-sqlite.md), and [manual integration](../how-to/manual-integration.md).
