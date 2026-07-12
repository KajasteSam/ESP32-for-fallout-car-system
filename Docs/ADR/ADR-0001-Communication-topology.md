# ADR-0001: Communication Topology

| Project | ESP32-fir-fallout-car-system |
| ADR | 0001 |
| Status | Proposed |
| Date | 2026-07-12
| Author | Sam |
---

## Context

Describe the problem that requires an architectural decision.
Architectural decision is needed for communicating data between all the independant modules. Communication is required for system functionality and for presenting information to the user. The system consists of three independent computing modules that must exchange commands and telemetry. Modules are Engine, Body and Raspberry. 

Communication architecture must support following:
- Raspberry Pi acts as system cordinator
- ESP modules must exchange telemetry with Raspbery Pi.
- Raspberry Pi must be able to send commands to both ESP modules.
- Direct communication between ESP modules is not allowed.
- Communication failures must be detectable.

If system fails ESP needs to be able to return to safe state and continue to work and wait for system to recover. 
---

## Decision
Raspberry Pi shall act as the system coordinator.
OVRSR_ENGINE and OVRSR_BODY communicates only with OVRSR_PI.
No direct communication is allowed between the ESP32 modules.
Raspberry Pi is responsible for routing commands and collecting telemetry.
If failure of ESP is detected system needs to be able to operate. 
ESP32 modules continue operating independently when communication is lost.
Each module owns its own functional domain and is responsible for executing commands related to that domain.

---

## Alternatives Considered
### Option A

Direct Engine ↔ Body communication.

Advantages:
Some operations can be automated without handlind the data with raspberry

Disadvantages:
System acts and user is not nessessarily notified. Molularity suffers. modules can become dependant on each other. 
Troubleshooting becomes more difficult because commands may bypass the system coordinator.

---

### Option B

Central coordinator (Selected)

Advantages: 
Each module acts as independant unit and can operate even if others fail. Clearer structure for system. Improved observability and easier diagnostics.

Disadvantages:
Central cordinator becomes critical prosess and communication may suffer if raspberry fails. Automation between modules is harder to implement

---

## Consequences

Positive consequences:
Future implementations are easier to include without rewriting every module.

Negative consequences:
Loss of Raspberry Pi disables inter-module communication.

Future limitations
Some inter-module automation requires Raspberry Pi to be available.
---

## Future Considerations
- Communication protocol
- Heartbeat mechanism
- Recovery strategy
- Message format
- Automatic system shutdown
- Communication security / authentication

## Decision Status

Accepted on 2026-07-12.