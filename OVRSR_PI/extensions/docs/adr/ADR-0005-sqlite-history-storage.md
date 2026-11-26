# ADR-0005: SQLite history storage

| Project | ESP32-for-fallout-car-system |
|---|---|
| ADR | 0005 |
| Status | Accepted and implemented in the standalone extension |

## Context

Maintenance, odometer, and diagnostic-event history must persist locally without requiring a server or a hardcoded application runtime path. Existing maintenance databases may contain records that must be preserved while mileage becomes optional; the new event contract also needs to remain distinct from legacy diagnostic rows.

## Decision

Use `VehicleHistoryDatabase` as the shared SQLite connection/schema helper for `MaintenanceStore`, `OdometerStore`, and `DiagnosticEventStore`. Require a caller-supplied file path, create parent directories, use a fresh connection for each operation, and initialize schema repeatably. Migrate the recognized legacy `vehicle_history` table transactionally by retaining it as `vehicle_history_legacy_v1` and copying rows into the nullable-mileage schema. Keep maintenance, odometer, and diagnostic event records in separate tables. Add diagnostic-event tables and their schema marker idempotently without rewriting legacy diagnostic rows.

## Alternatives considered

- Add a database server: rejected as unnecessary for local extension persistence.
- Hardcode the application's database path: rejected because this extension is not integrated and must remain independently configurable.
- Drop and recreate the legacy maintenance table: rejected because existing maintenance and diagnostic rows must be preserved.
- Use SQLite `:memory:`: unsupported because operations deliberately open fresh connections.

## Consequences

The database remains local and the stores can share one file without coupling their record models. Diagnostic event details and lifecycle transitions are append-only; their schema and transition triggers remain separate from maintenance and odometer data. Callers must choose and protect the path. Restore and schema migration require care; unknown schemas are rejected rather than overwritten. Operations use SQLite transactions, and odometer sequence checks/inserts and diagnostic lifecycle changes use `BEGIN IMMEDIATE`.

## Implementation status

Implemented, including a recognized legacy-schema migration with rollback on failure, per-component schema version markers, parameterized SQL, constraints/indexes, and persistence/concurrency tests. Diagnostic events use separate append-only tables and an additive schema version. Application-level backup location, retention, and recovery policy remain undecided.

Related: [SQLite data ownership](../concepts/data-ownership-and-sqlite.md), [runbook](../RUNBOOK.md).
