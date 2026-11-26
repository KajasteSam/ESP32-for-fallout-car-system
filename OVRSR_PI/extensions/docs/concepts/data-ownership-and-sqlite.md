# Data ownership and SQLite persistence

Each layer owns a narrow responsibility:

| Layer | Owns |
|---|---|
| `MaintenanceStore` | Maintenance validation, CRUD, and deletion-confirmation contract. |
| `OdometerStore` | Odometer validation, chronological sequence checks, and correction audit entries. |
| `DiagnosticEventStore` | Immutable diagnostic event occurrence persistence and append-only lifecycle transitions. |
| `VehicleHistoryDatabase` | Caller-supplied path, connection lifecycle, schema initialization, and recognized legacy migration. |
| Pygame controllers/renderers | User input and presentation; they use stores and do not execute SQL. |
| Assistant `ReadOnlyToolset` | Validated read-only provider results; it does not receive database connections. |
| Application owner | Database location, backups, permissions, startup/migration timing, and integrated resource lifecycle. |

All three stores accept a file path and create parent directories. The shared helper opens a new connection per operation, enables foreign keys, sets a five-second busy timeout, and closes the connection afterward. `:memory:` is not supported. The maintenance table `vehicle_history` can also contain legacy diagnostic rows; assistant maintenance methods filter to `entry_type='maintenance'`. New diagnostic event occurrences use separate `diagnostic_events` and `diagnostic_event_lifecycle` tables. Odometer history uses separate `odometer_readings` and `odometer_corrections` tables.

Schema initialization is repeatable. For the recognized legacy maintenance schema with a non-nullable mileage field, the helper renames the old table to `vehicle_history_legacy_v1`, creates the nullable-mileage schema, and copies existing rows and IDs, including diagnostic rows. It refuses to overwrite an existing legacy backup table or migrate an unrecognized schema. A schema-version row records maintenance-history version 2.

Store operations use parameterized SQL. SQLite context managers commit successful operations and roll back failures; schema changes, sequence-sensitive odometer writes, and diagnostic event lifecycle transitions use `BEGIN IMMEDIATE`. A diagnostic event and its initial active transition are created atomically. Event details cannot be updated/deleted, and lifecycle history is append-only. A maintenance insert reads the inserted row in the same transaction before returning it. Odometer effective readings are computed from the base row plus the latest correction audit entry.

The database path is data ownership, not a hidden default. The project owner must decide its production location, backup/restore procedure, migration window, and retention. Use SQLite's backup API for consistent copies and stop writes before restore; see the [runbook](../RUNBOOK.md).

See [ADR-0005](../adr/ADR-0005-sqlite-history-storage.md), [ADR-0008](../adr/ADR-0008-diagnostic-event-history.md), [diagnostic event history](../../diagnostic_history/README.md), [maintenance versus odometer](maintenance-and-odometer.md), and [manual integration](../how-to/manual-integration.md).
