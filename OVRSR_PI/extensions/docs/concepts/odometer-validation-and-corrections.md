# Odometer readings, validation, and corrections

An odometer entry is a dated observation, not a maintenance record. The current model requires a timezone-aware ISO-8601 date-time, a non-negative integer mileage, unit `km`, and source `manual` or `vehicle_telemetry`. Optional notes carry context. New timestamps are normalized to UTC.

`OdometerStore` orders readings by timestamp and ID and checks effective values against their chronological neighbors. A lower value, or an out-of-order insertion that would make a later accepted value lower than its predecessor, raises `OdometerSequenceError`. The store does not decide that the odometer was reset, replaced, or read incorrectly; the cause remains a human/domain decision.

For a confirmed transcription mistake, `correct_reading()` appends a row to `odometer_corrections`. The new effective value is used by history/latest queries, while the initial reading and every correction remain represented in the database. A reason and changed mileage are required, and the correction must preserve the non-decreasing chronological sequence.

The Pygame page provides a review/confirm step for corrections. Its `H` audit view is read-only and displays the reading identity, original and current values, and every correction's ID, before/after values, timestamp, and reason. Long audit histories can be scrolled; ordinary UI operations cannot edit or delete audit entries.

No telemetry ingestion, unit conversion, reset workflow, replacement-odometer workflow, or service interval logic is implemented. A `vehicle_telemetry` source label alone does not mean that telemetry is connected.

See [ADR-0006](../adr/ADR-0006-independent-odometer-corrections.md) and [odometer how-to](../how-to/odometer-history.md).
