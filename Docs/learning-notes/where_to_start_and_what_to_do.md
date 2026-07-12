OVRSR Project Mentoring Plan

Vision

Build a professional embedded system around Raspberry Pi 5 + Engine

ESP32 + Body ESP32 while learning embedded software engineering and

producing portfolio-quality work.

Principles

\- Real product mindset

\- Documentation is part of Definition of Done

\- Modular architecture

\- Architecture decisions documented (ADR)

\- Code reviews

\- Git workflow

\- Learn hardware, Arduino abstraction and ESP-IDF concepts

Documentation

\- README

\- Architecture
 OVRSR
 Raspberry Pi
 ↓
 Engine ESP32
 ↓
 Body ESP32
 ↓
 Vehicle
\- Specifications
 Modulename
 Purpose
 Interfaces
 Responsibilities
 Limitations
 Future work

 or

 Message
 Header
 Payload
 CRC
 Meaning
\- ADR
 Title:
 Decision:
 Alternatives:
 Reason:
\- Developer Guide(How to)
 esim:
 Clone repository
 Install PlatformIO
 Compile
 Flash
 Debug
\- Operations/Runbook
 esim:
 ESP32 does not boot
 ↓
 Check power
 ↓
 Check UART
 ↓
 Check flash
 ↓
 ...
\- Reference
 esim:
 GPIO allocation
 UART protocol
 Pin map
 Sensor list
 Voltage limits
 Message IDs
\- Hardware

\- Learning Notes
 what did you learn, what supriced you what is worth remembering
\- Development Log
 Sprint 3
 Goals
 Completed
 Problems
 Next iteration

\- Design Review
 What problem are we solving?
 What are the options?
 What are the risks?
 How do we test the solution?
 How is this documented?
\- requirements traceability
 esim:
 REQ-001
 Kuljettajan tulee voida ohjata valopalkkia puhekomennolla.
 ↓
 ADR-0008
 Valittu UART-protokolla Raspberry Pi:n ja Body-ESP32:n välille.
 ↓
 SPEC-Body-Lighting
 ↓
 Implementation
 ↓
 Test Case TC-014

Learning Flow

For each topic: 1. Hardware 2. Arduino implementation 3. ESP-IDF

implementation 4. Architecture discussion 5. Decision for OVRSR

Repository

OVRSR/ - docs/ - architecture/ - specifications/ - adr/ - guides/ -

operations/ - reference/ - learning/ - development-log/ - hardware/ -

ovrsr-engine/ - ovrsr-body/ - ovrsr-pi/

Development Cycle

Requirement -> Architecture -> Implementation -> Verification ->

Documentation -> Merge

Traceability

REQ -> ADR -> SPEC -> Implementation -> Test

Immediate Roadmap

1\. ESP32 architecture

2\. PlatformIO architecture

3\. GPIO abstraction

4\. Scheduling

5\. UART

6\. FreeRTOS

7\. Sensors

8\. Raspberry Pi communication

9\. Integration