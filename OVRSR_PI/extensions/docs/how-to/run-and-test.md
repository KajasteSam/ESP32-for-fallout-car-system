# Run and extend the extension tests

From `OVRSR_PI`, run each extension test package:

```sh
python -m unittest discover -s extensions/local_assistant/tests -t extensions -v
python -m unittest discover -s extensions/maintenance_history/tests -t extensions -v
```

Both commands were run successfully during documentation preparation: 21 assistant tests and 21 maintenance/odometer tests. There is no separate extension-wide test runner; run both commands to cover the existing extension suites.

## What the tests cover

- Assistant routing for maintenance, sensor, general-knowledge, and unsupported vehicle questions.
- Missing, stale, malformed, and invalid telemetry or maintenance data.
- Tool allowlist, output schemas, provenance, TTS handoff, and mocked worker lifecycle/errors/results.
- Maintenance CRUD, validation, optional mileage, persistence, legacy migration, deletion confirmation, and concurrent inserts.
- Odometer validation, chronology, latest reading, correction audit history, and persistence after reopening.
- Pygame page rendering using mocks, long-content wrapping/scrolling, form validation, and confirmation interactions.

Tests use temporary SQLite files and mocked Pygame/audio/AI providers. They do not require a microphone, model files, a display, network access, vehicle telemetry, ESP32 hardware, or a Raspberry Pi.

## Adding coverage

Place tests under the corresponding package's `tests/` directory and follow its current `unittest` style. Prefer deterministic fake providers, temporary database paths, and mocked Pygame surfaces. Add tests for both successful and unavailable/invalid results when changing provider-facing behavior. Preserve existing tests and do not replace safety checks with permissive fixtures.

For operational setup, database backup, and failure handling, see the [runbook](../RUNBOOK.md).
