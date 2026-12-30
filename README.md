Set-Location "D:\Relay-Voice-AI-GitHub"

@'
<div align="center">

# Relay

### Intelligent Voice AI for Service Operations

Automate customer conversations, appointment management and technician dispatch through a multilingual, stateful AI agent system.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Agent_Orchestration-1A4731?style=flat-square)
![LangChain](https://img.shields.io/badge/LangChain-Structured_AI-1C3C3C?style=flat-square&logo=langchain&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-336791?style=flat-square&logo=postgresql&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-47A248?style=flat-square&logo=mongodb&logoColor=white)

[Watch Demo](demo/VisitPilot-Demo.mp4) · [Architecture](#system-architecture) · [Installation](#getting-started) · [Documentation](#documentation)

</div>

---

![Relay Call Studio](docs/screenshots/studio.png)

## Overview

Relay is a local Voice AI platform that brings conversational intelligence and operational decision-making into a unified service management system.

It handles appointment confirmations, cancellations, rescheduling, appliance fault collection and technician allocation through natural English and Hindi conversations.

The system combines model-assisted language understanding with deterministic business rules, structured outputs, database transactions and human oversight.

## Core capabilities

| Capability | Description |
|---|---|
| Conversational Voice AI | Microphone-based conversations with speech recognition, synthesized responses and text fallback |
| Multi-agent orchestration | Stateful LangGraph workflows with conditional routing and human intervention |
| Multilingual understanding | English, Hindi and mixed-language customer responses |
| Intelligent scheduling | Technician availability, skill matching, appointment modifications and conflict prevention |
| Waiting-list management | Recovery of released appointment slots through eligible waiting customers |
| Grounded knowledge retrieval | Verified service information and pricing through bilingual FAQ retrieval |
| Human-in-the-loop | Safety escalation, unresolved scheduling conflicts and independent question follow-up |
| Observability | Agent decisions, execution timings, structured events and LangSmith integration |
| Persistent storage | PostgreSQL transactions and MongoDB conversation documents |

## System architecture

![Relay Agent Architecture](docs/diagrams/agent-flow.svg)

Relay separates conversation processing into three specialized agents.

| Agent | Responsibility |
|---|---|
| Calling Agent | Captures customer intent, keypad selections and call outcomes |
| Detail Agent | Extracts appliance issues, landmarks, dates and preferred time windows into validated structured data |
| Decision Agent | Evaluates availability, manages reservations, applies business rules and generates explainable outcomes |

LangGraph maintains conversation state and supports conditional routing, checkpoints and resumable human interrupts.

Language models assist interpretation of customer responses. A deterministic scheduling layer validates availability and controls reservation changes.

### Voice processing pipeline

![Relay Voice Pipeline](docs/diagrams/voice-runtime.svg)

The speech pipeline supports cloud and offline recognition paths, including:

- Groq and Gnani speech recognition.
- Vosk offline recognition.
- Optional local Whisper transcription.
- Groq and Gemini model-assisted language understanding.
- Gnani or device-based speech synthesis.
- Editable transcripts, keypad inputs and typed responses.

Provider availability and device quality influence recognition accuracy and response latency.

## Conversational intelligence

Relay supports multi-turn interaction, contextual field extraction and changes in customer preferences.

For example, a customer can respond:

> Yes, my AC is leaking water. I live near City Mall and would prefer a morning appointment.

The system extracts the repair issue, landmark and preferred time, checks technician availability and requests confirmation before committing a reservation.

It also supports:

- Clarification of incomplete or ambiguous information.
- Preservation of previously collected details.
- Alternative appointment suggestions.
- Read-back verification before scheduling.
- Recovery from irrelevant responses.
- Grounded answers to service-related questions.
- Explicit escalation for urgent or unresolved situations.

## Data architecture

![Relay Database Architecture](docs/diagrams/storage-model.svg)

Relay uses a hybrid persistence architecture.

### PostgreSQL

Stores structured operational data:

- Customers and service visits.
- Technicians and appointment reservations.
- Waiting-list entries.
- Call responses and transactional events.

A database-level uniqueness constraint protects technician availability:

```sql
UNIQUE (tech, day, slot)
```

Scheduling changes are committed through transactions to maintain consistency.

### MongoDB

Stores flexible conversation documents containing:

- Customer utterances and agent responses.
- Extracted information.
- Agent decisions and reasoning.
- Human escalation indicators.
- Processing metrics and event metadata.

A transactional outbox pattern supports retryable synchronization between the relational and document stores.

<details>
<summary><strong>Live database inspector</strong></summary>

![Live Database Inspector](docs/screenshots/database.png)

The database inspector queries PostgreSQL and MongoDB independently, exposing appointment records, conversation documents and scheduling conflicts.

</details>

## Knowledge retrieval

Relay implements lightweight retrieval-augmented generation using a curated bilingual service knowledge base.

The retrieval layer provides approved answers for supported topics, including inspection fees, service charges, payment methods and operating hours.

Unknown repair estimates are referred for human follow-up. Unsupported pricing information is never treated as a verified quote.

## Technology stack

| Layer | Technologies |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Agent orchestration | LangGraph |
| LLM integration | LangChain, Groq, Gemini |
| Speech processing | Gnani, Groq, Vosk, optional Whisper |
| Structured validation | Pydantic |
| Relational storage | PostgreSQL, SQLAlchemy |
| Document storage | MongoDB, PyMongo |
| Frontend | JavaScript, HTML, CSS, Web Audio |
| Observability | LangSmith, execution metrics |
| Testing | Pytest, scenario evaluation |

## Getting started

### Prerequisites

- Windows x64.
- Python 3.12.
- Internet access for initial dependencies.
- Microphone for voice interaction, optional for text mode.

### Installation

Clone the repository:

```powershell
git clone https://github.com/ShreyashN16/Relay-Voice-AI-Agent.git
cd Relay-Voice-AI-Agent
```

Launch with native PostgreSQL and MongoDB:

```powershell
.\START_WITH_DATABASES.bat
```

The launcher prepares the Python environment, locates or downloads database binaries and starts the application on an available local port.

Docker Desktop is not required.

### Configure AI providers

```powershell
.\SETUP_KEYS.bat
```

Configure your own API keys based on the providers you intend to use.

| Environment variable | Purpose |
|---|---|
| `GROQ_API_KEY` | Language inference and speech transcription |
| `GEMINI_API_KEY` | Language inference |
| `GNANI_API_KEY` | Speech services |
| `LANGSMITH_API_KEY` | Hosted execution tracing |

Credentials remain in a private `.env` file.

For offline recognition models:

```powershell
.\.venv\Scripts\python.exe scripts/fetch_models.py
```

For lightweight local operation with SQLite:

```powershell
.\START_WINDOWS.bat
```

## Integration architecture

![Relay Integration Architecture](docs/diagrams/integration.svg)

The proposed external integration connects booking platforms, telephony services, service management APIs and operator workflows.

The local API implements appointment management, speech processing, conversation turns and database inspection. External telephony, signed webhooks and production authentication are documented as proposed extensions.

[View detailed integration architecture](docs/Integration.pdf)

## Evaluation and observability

Relay includes automated regression tests, structured-output validation, scheduling conflict checks and conversation recovery scenarios.

Recorded reference results:

| Evaluation | Result |
|---|---|
| SQLite conversation recovery suite | 127 tests passed |
| Conversation scenario suite | 8/8 passed |
| Earlier native database integration suite | 118 tests passed |

These results refer to the recorded builds and environments described in the validation documentation.

Run the tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scenario_check.py
```

![Agent Execution Insights](docs/screenshots/insights.png)

Hosted tracing can be configured through LangSmith. Local execution logs and node-level timings remain available without hosted tracing.

## Documentation

| Resource | Description |
|---|---|
| [Agent architecture](docs/diagrams/agent-flow.svg) | State transitions and conditional routing |
| [Voice pipeline](docs/diagrams/voice-runtime.svg) | Speech processing and provider resilience |
| [Database schema](schema.sql) | Relational structure and integrity constraints |
| [Scheduling query](docs/schedule.sql) | Technician-wise schedule retrieval |
| [MongoDB example](docs/mongo-example.json) | Conversation event structure |
| [Integration design](docs/Integration.pdf) | External platform architecture |
| [Validation](docs/validation.md) | Regression scenarios and recorded results |
| [Native database guide](NATIVE_DATABASES.md) | Database configuration and troubleshooting |

## Project structure

```text
Relay/
├── main.py              # FastAPI application
├── workflow.py          # LangGraph orchestration
├── language.py          # NLP and grounded retrieval
├── recovery.py          # Conversation recovery
├── providers.py         # AI provider integrations
├── winmic.py            # Native microphone interface
├── local_voice.py       # Offline speech processing
├── storedb.py           # Database persistence
├── schema.sql           # PostgreSQL schema
├── static/              # Web application
├── tests/               # Automated tests
├── docs/                # Technical documentation
└── demo/                # Product walkthrough
```

## Project scope

Relay runs as a local service operations simulator using fictional records. Live telephone calling, authenticated multi-user deployment and external booking platform connections are future integration possibilities.

---

<div align="center">

**Built by [Shreyash Shrikant Nimbhorkar](https://github.com/ShreyashN16)**

Applied AI · Voice Intelligence · Agentic Systems · Backend Engineering

[GitHub](https://github.com/ShreyashN16) · [LinkedIn](https://www.linkedin.com/in/shreyash-shrikant-nimbhorkar)

</div>
'@ | Set-Content -Path "README.md" -Encoding UTF8

# Clean supporting documentation language
$doc = "docs\validation.md"

if (Test-Path $doc) {
    $content = Get-Content $doc -Raw

    $content = $content.Replace(
        "Validation and assignment coverage",
        "System validation and regression testing"
    ).Replace(
        "Earlier Interview Edition",
        "Earlier native-database build"
    ).Replace(
        "Mandatory cases",
        "Regression scenarios"
    ).Replace(
        "Assignment deliverables",
        "Engineering reference"
    ).Replace(
        "Use only the verified status of the target environment in your interview.",
        "Interpret results within their recorded test environments."
    )

    Set-Content $doc $content -Encoding UTF8
}

# Commit each updated file separately
$files = @("README.md", "docs/validation.md")

foreach ($file in $files) {
    if (Test-Path $file) {
        git add -- $file
        git diff --cached --quiet -- $file

        if ($LASTEXITCODE -eq 1) {
            git commit --only -m "Refine project documentation: $file" -- $file

            if ($LASTEXITCODE -ne 0) {
                throw "Commit failed for $file"
            }
        }
    }
}
