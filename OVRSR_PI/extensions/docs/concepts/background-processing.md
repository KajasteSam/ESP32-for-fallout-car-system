# Background processing and UI responsiveness

Pygame event collection, screen updates, and rendering need to remain responsive. Provider calls are synchronous and may block, so `AssistantWorker` moves assistant requests to one daemon thread and uses queues to communicate with the application.

The application submits a request and receives an integer request ID. It polls `poll_results()` from the normal event loop; the worker never touches Pygame surfaces. Each result carries the request ID, operation, and either an `AssistantTurn` or provider error details.

The request queue has a default capacity of 32; a full queue is reported as an error rather than silently dropping a request. A listen request uses a finite wake timeout. A completed listen with no activation has no turn and no error. Provider exceptions are delivered as error results.

Shutdown is cooperative: `stop()` prevents future submissions, cancels requests still waiting in the queue with a `WorkerStopped` result, and optionally waits for a bounded duration. The worker cannot interrupt a model/audio provider call already in progress; a timed-out stop returns `False` while that call continues. The application should request stop and join outside the UI loop. A provider with device/model resources needs its own lifecycle because no close/cancel protocol is defined.

The maintenance and odometer controllers call their store methods synchronously; this worker does not make SQLite-backed page actions asynchronous.

See [ADR-0004](../adr/ADR-0004-background-assistant-worker.md), [manual integration](../how-to/manual-integration.md), and the [runbook](../RUNBOOK.md).
