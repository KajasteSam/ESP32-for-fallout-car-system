# Technology Roadmap

| Project      | ESP32-fir-fallout-car-system |
| ------------ | ---------------------------- |
| Document     | Technology Roadmap           |
| Version      | 0.0.1                        |
| Status       | Draft                        |
| Author       | Sam                          |
| Last Updated | 12.07.2026                   |

---

# 1. Purpose

This document describes the planned introduction of technologies used in the project. The goal is to keep the system architecture simple during early development while gradually introducing more advanced technologies for learning and future expansion.

---

# 2. Development Philosophy

The project follows these principles:

* Build one subsystem at a time.
* Introduce one new technology at a time.
* Ensure every subsystem is fully functional before increasing complexity.
* Learn technologies in the same order they would typically appear in a professional embedded software project.
* Keep module interfaces independent of implementation details whenever practical.

---

# 3. Development Phases

## Phase 1 – Core Embedded System

Objective:

Create a fully working distributed embedded system.

Technologies:

* ESP-IDF
* FreeRTOS
* UART communication
* Raspberry Pi
* Communication abstraction layer

Expected outcome:

* Engine ESP communicates with Raspberry Pi.
* Body ESP communicates with Raspberry Pi.
* Communication layer hides the physical transport implementation.
* Heartbeat mechanism detects communication failures.
* Safe-state behaviour is implemented for communication loss.

---

## Phase 2 – MQTT Integration

Objective:

Learn MQTT without changing the communication architecture.

Technologies:

* Mosquitto MQTT Broker
* Publish / Subscribe
* Topics
* MQTT clients

Architecture:

UART remains the physical communication method between modules.

MQTT is introduced only inside the Raspberry Pi software stack.

The ESP modules are unaware of MQTT.

Expected outcome:

* Raspberry publishes received events to MQTT.
* Internal applications subscribe to MQTT topics.
* UART remains the only transport between hardware modules.

---

## Phase 3 – Diagnostics

Objective:

Build internal diagnostic tools.

Examples:

* Live telemetry viewer
* Event logger
* System status monitor
* Debug console

All diagnostic applications consume MQTT events instead of communicating directly with ESP modules.

---

## Phase 4 – User Services

Possible future services:

* Voice recognition
* Ambient audio
* Dashboard
* Configuration manager

Services communicate using MQTT events whenever appropriate.

---

# 4. Communication Strategy

The project separates communication into two independent layers.

## Physical transport

Current implementation:

* UART

Future possibilities:

* Wi-Fi
* CAN Bus
* Ethernet

Changing the transport layer should not require changes to application logic.

---

## Internal Event Bus

MQTT is used as the internal event distribution system running on Raspberry Pi.

Responsibilities:

* Publish events
* Subscribe to events
* Decouple software components
* Simplify future extensions

MQTT is not responsible for communication between hardware modules.

---

# 5. Long-Term Goals

The project aims to provide practical experience with:

* Embedded software architecture
* ESP-IDF
* FreeRTOS
* Communication abstraction
* UART
* MQTT
* Distributed embedded systems
* Professional documentation
* Maintainable software design
* Fault isolation
* Modular software architecture
