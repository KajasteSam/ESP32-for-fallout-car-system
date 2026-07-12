# System Architecture
| Project | ESP32-fir-fallout-car-system |
| Document | System Architecture |
| Version | 0.0.1 |
| Status | Approved |
| Author | Sam |
| Last Updated | 2026-07-12 |
| Review Status | Approved

## 1. Purpose

The purpose of the Overseer system is to modernize and retrofit an old car. The car is from 1996 and lacks proper functionality for monitoring engine conditions, turning on lights, or controlling various devices. At the same time, the goal is to customize the car to fit a Fallout theme.

---

## 2. Design Goals

Project goals.

- Modular architecture
- Fault isolation
- Easy maintenance
- Professional documentation
- Embedded software engineering best practices.
- Scalability
- Clear module ownership

---

## 3. System Overview

System is built on three separately working modules.

Raspberry Pi cordinates the distriputed embedded system and provides the user inteface.

The Engine ESP32 is responsible for engine-related sensing and processing.

The Body ESP32 is responsible for cabin electronics, lighting and auxiliary systems.  

---

## 4. System Responsibilities


### OVRSR_PI

Raspberrys resposibilities include handling voice regognition, handling ambient and overiseer audio, displaying user Ui, receiving information from Engine and Body ESPs, receiving imputs thorugh Touch UI and prosessing video signals.

List of responsibilities:

- Voice regognition
- Audio handling
- Touch UI
- Reverce camera
- Diagnostics display
Detailed implementation is documented in module-specific documentation.
### OVRSR_ENGINE

Engine ESP32 responsibilities include prosessing RPM speed and sending it to raspberry, receiving data from sensors and relaying relevant data or creating and sending warning to raspberry.

List of responsibilities:

- Engine temperature
- Coolant temperature
- Oil temperature
- Reverse sensor
- Vehicle speed (RPM)
Detailed implementation is documented in module-specific documentation.
### OVRSR_BODY

Body ESP32 responsibilities include  receiving commands from raspberry pi and prosessing its functions accordingly, receiving sensor data and relying relevant information to raspberry pi.

List of responsibilities:

- Work light control
- Light bar control
- Cabin RGB light control
- Cabin Blower control
- Trailer Engage sensor
Detailed implementation is documented in module-specific documentation.
---

## 5. Design Principles

Architecture rules.
- Single Source of Truth
- Single Responsibility
- Domain Ownership
- Loose Coupling
- High Cohesion

---

## 6. Module Communication
Engine ESP  <----UART---->  Raspberry Pi
Body ESP    <----UART---->  Raspberry Pi
There is no direct communication between OVRSR_ENGINE and OVRSR_BODY.
---

## 7. Repository Structure

Current repository structure.
├── docs/
│   ├── adr/
│   ├── architecture/
│   ├── hardware/
│   └── learning-notes/
OVRSR_ENGINE/
├── app/
├── communication/
├── domain/
├── hal/
├── platform/
├── services/
├── tests/
OVRSR_BODY/
├── app/
├── communication/
├── domain/
├── hal/
├── platform/
├── services/
├── tests/
OVRSR_PI/
├── app/
├── communication/
├── domain/
├── hal/
├── platform/
├── services/
└── tests/
---

## 8. Future Expansion
No planned expansions at the current project phase.
(Brief description of expected future modules and expansion.)


---

## 9. Related Documents
(when I have these I will add links to them here)
ADR
Hardware
Learning Notes
README