# ADR-0006: Independent odometer history and corrections

| Project | ESP32-for-fallout-car-system |
|---|---|
| ADR | 0006 |
| Status | Accepted and implemented in the standalone extension |

## Context

Maintenance mileage is optional and is not necessarily the exact odometer value at the time of service. Mileage readings also need to remain meaningful independently of maintenance events. A decreasing or out-of-order reading must not be silently accepted or interpreted as an odometer reset.

## Decision

Store odometer readings in their own table and expose them through `OdometerStore`, separately from maintenance CRUD. Use kilometres as the only current unit and label sources as `manual` or `vehicle_telemetry`. Reject an insertion or correction that would make the chronological effective sequence decrease. Corrections append an audit row containing previous and corrected mileage, correction time, and reason; they do not overwrite the original reading.

## Alternatives considered

- Derive the odometer from maintenance mileage: rejected because maintenance mileage is optional and not a dependable reading stream.
- Automatically copy the latest odometer into maintenance records: rejected because the latest reading may not match the maintenance time.
- Silently accept lower mileage as a reset/replacement: rejected because the cause is unknown and requires explicit handling.
- Overwrite incorrect readings: rejected because it loses correction history.

## Consequences

Maintenance and odometer persistence remain independent while sharing the same SQLite file helper. Future telemetry ingestion can use the `vehicle_telemetry` source label but is not implemented. Corrections remain queryable through the store; the current UI asks for confirmation but does not render the full correction log.

## Implementation status

Implemented with validation, chronological ordering, sequence checks, correction audit history, and persistence tests. Automatic telemetry, unit conversion, reset/replacement workflows, and service intervals are not implemented.

Related: [maintenance versus odometer](../concepts/maintenance-and-odometer.md), [odometer corrections](../concepts/odometer-validation-and-corrections.md).
