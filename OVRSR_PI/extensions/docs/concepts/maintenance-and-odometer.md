# Maintenance history versus odometer history

Maintenance entries and odometer readings describe different events and are stored independently.

| Maintenance record                                | Odometer reading                        |
|---------------------------------------------------|-----------------------------------------|
| A service/repair event with type, description,    | A mileage observation with date/time,   |
|  parts, notes, date/time, and optional mileage.   | value, unit, source, and optional note. |
|---------------------------------------------------|-----------------------------------------|
| Persisted in `vehicle_history`                    | Persisted in `odometer_readings`        | 
| through `MaintenanceStore`.                       | through `OdometerStore`.                |
|---------------------------------------------------|-----------------------------------------|
| Mileage may be unknown and is not required.       | Mileage is required, non-negative, and  |
|                                                   | currently expressed only in kilometres. |
|---------------------------------------------------|-----------------------------------------|
| Can be created, updated, or deleted through the   | Can be added or corrected;              |
| maintenance store; deletion requires a confirmer  | corrections are retained as audit       |
| contract.                                         | entries.                                |
|---------------------------------------------------|-----------------------------------------|

Neither record type creates the other. The latest known odometer reading may be offered as a convenience when entering a service event, but it is not automatically copied: it may have been observed before or after the maintenance event.

Both stores share `VehicleHistoryDatabase` and can use one configurable SQLite file, while maintaining separate tables and API responsibilities. The assistant toolset currently exposes maintenance history but not odometer data.

See [ADR-0006](../adr/ADR-0006-independent-odometer-corrections.md), [maintenance how-to](../how-to/maintenance-history.md), and [odometer how-to](../how-to/odometer-history.md).
