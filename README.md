<div align="center">

# Relay — Voice AI for Repair Dispatch

**Confirm visits. Capture repair details. Allocate technician time.**

![Relay system overview](docs/diagrams/overview.svg)

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](requirements.txt)
[![LangGraph](https://img.shields.io/badge/LangGraph-stateful%20agents-12664a)](workflow.py)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-transactions-336791?logo=postgresql&logoColor=white)](schema.sql)
[![MongoDB](https://img.shields.io/badge/MongoDB-turn%20documents-168c52?logo=mongodb&logoColor=white)](storedb.py)
[![Evaluation](https://img.shields.io/badge/Assignment%20cases-8-12664a)](docs/validation.md)

[**Demo video**](demo/VisitPilot-Demo.mp4) · [Quick start](#quick-start-windows) · [Agent flow](#agent-architecture) · [Integration design](docs/Integration.pdf) · [Validation](docs/validation.md)

</div>

## Problem and solution

A repair service has 10 visits booked for tomorrow, three technicians and four waiting customers. Unconfirmed visits waste technician time. Relay simulates the outbound call, gathers repair details in English or Hindi, and produces a qualified dispatch schedule with an auditable reason for each decision. It preserves the original reservation until a replacement is accepted, offers freed slots to eligible waiting customers, and escalates urgent cases.

**Scope:** local text and voice simulation using fictional customers. There are no external telephone calls, real customer records or production authentication. The booking-platform connection is a design deliverable.

![Call studio showing an approved mock visit](docs/screenshots/studio.png)
<sub>Captured in the earlier Interview Edition browser validation. Dates are illustrative and the current recovery patch is documented below.</sub>

## Quick start (Windows)

**Requirements:** Windows x64, Python 3.12 with the Python launcher, internet for first-time dependencies and database binaries. A microphone is optional. No Docker Desktop required.

1. Clone or download the repository.
2. Run the native database launcher from its root.

   ```powershell
   .\START_WITH_DATABASES.bat
   ```

   On the first run, the launcher installs Python packages into `.venv` and finds installed PostgreSQL/MongoDB binaries or downloads them into the ignored `data/native/` folder (roughly 1 GB). It picks available loopback ports. Open the URL printed after **Relay ready**.

3. In a second terminal, verify the running services.

   ```powershell
   .\CHECK_RUNNING.bat
   ```

   Open **Live databases** in Call Studio to inspect actual SQL rows, MongoDB documents and duplicate-slot counts.

For a lightweight rehearsal, run `START_WINDOWS.bat` (SQLite mode). This is a fallback and does not demonstrate PostgreSQL + MongoDB.

**Optional provider setup:** run `SETUP_KEYS.bat` and enter your own Gnani, Groq, Gemini and LangSmith keys. Never commit `.env`. See [native database setup and troubleshooting](NATIVE_DATABASES.md). To install missing offline recognition models, run `.\.venv\Scripts\python.exe scripts/fetch_models.py` after startup. Text mode works without them.  For optional long-reply local Whisper, run `ENABLE_LOCAL_WHISPER.bat` after startup.

## Demonstrate in two minutes

| Step | What to do | Expected evidence |
|---|---|---|
| Confirm and collect | Select V01 → press 1 → “My AC is leaking near City Mall, nine to eleven” → approve the read-back | Structured problem, landmark, slot and confirmed status |
| Reschedule | Ask for a different date or available slot → approve | Old reservation retained until approval, new allocation checked |
| Recover capacity | Cancel V10 → select waiting customer V13 and accept the offered slot | Released slot offered in queue order, no double booking |
| Grounded FAQ | Ask “What is the inspection fee?” | ₹299 inspection fee, source P1; parts separate |
| Human handoff | On another visit report “There is a burning smell” | Urgent case, dispatch blocked, human review |
| Verify persistence | Open Live databases and run eight checks under Call insights | PostgreSQL rows, MongoDB turn documents, independent test results |

The mock campaign's date is calculated in `Asia/Kolkata`. For a fresh seed, use Reset only on a disposable demo campaign; it deletes current SQL entries and retains archived MongoDB turns.

## Agent architecture

![LangGraph agent workflow with recovery and human interrupts](docs/diagrams/agent-flow.svg)

| Agent | Implementation | Responsibility |
|---|---|---|
| Calling | [workflow.py](workflow.py) | Menu (1 confirm / 2 cancel / 3 reschedule), wrong key and no-answer records |
| Detail | [language.py](language.py), [speech_fields.py](speech_fields.py) | Bilingual extraction through rules, LangChain prompts and Pydantic structured output |
| Decision | [workflow.py](workflow.py), [recovery.py](recovery.py), [storedb.py](storedb.py) | Availability, approval, cancellation, waiting-list recovery, response and one-line reason |

LangGraph uses a typed `Turn` state, conditional routing and SQLite checkpoints for interrupts. The operator can hold, cancel or reopen eligible reviews. A knowledge gap queues a question independently; it does not need to terminate an otherwise valid booking.

<details>
<summary><strong>Voice pipeline and resilience</strong></summary>

![Voice pipeline](docs/diagrams/voice-runtime.svg)

Browser or native Windows microphone capture feeds a WAV transcription endpoint. Groq/Gnani can provide cloud transcription, with Vosk offline and optional local Whisper when available. LangChain assists ambiguous extraction and read-only intent classification. The agent validates fields before scheduling. Gnani or device speech plays the response. Typed replies and keypad inputs remain available, and transcript review is used for uncertain recognition. Timings in Call insights are measurements of the relevant stages, with no fixed real-world latency guarantee.

</details>

## RAG / FAQ grounding

The curated bilingual knowledge base in [language.py](language.py) uses LangChain documents, phrase-based retrieval and approved answers. No vector service is required for the four-document corpus.

| Source | Mock FAQ / price |
|---|---|
| P1 | Inspection ₹299, parts separate |
| P2 | Basic AC servicing ₹599, excluding parts |
| F1 | Cash or UPI |
| F2 | Service 09:00–18:00, break 13:00–14:00 |

An unknown total repair cost is not equated with the inspection fee. The system acknowledges the knowledge gap and queues the question for a human. Ordinary misunderstandings can be clarified; urgent reports, opt-out, explicit handoff or four unresolved slot conflicts have separate policies.

## Data and scheduling integrity

![Database model and transactional outbox](docs/diagrams/storage-model.svg)

- **PostgreSQL** ([schema](schema.sql)) owns structured customers, visits, technicians, waiting list, reservations, intake tokens and call-response outbox rows. Transactions and `UNIQUE(tech, day, slot)` prevent two reservations for a technician in the same window. Availability checks consider date and appliance skill.
- **MongoDB** (`visitpilot.turns`) stores nested transcripts, extraction, decision reason, human-required flag, FAQ source and node timing. Its document model suits optional and evolving conversation fields.
- **Outbox:** a turn and its scheduling effects commit in SQL first. Mongo documents are upserted by event ID; failed writes remain unsynced for retry. Live JSON snapshots are independent reads, so the stores can differ temporarily.

**Required SQL query:** [tomorrow's dispatch schedule by technician](docs/schedule.sql).

```sql
SELECT t.name AS technician, s.day, s.slot, v.id, c.name, v.appliance, v.reason
FROM schedule s JOIN technicians t ON t.id = s.tech
JOIN visits v ON v.id = s.visit JOIN customers c ON c.id = v.id
WHERE s.day = (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Kolkata')::date + 1
  AND v.status IN ('Confirmed', 'Rescheduled')
ORDER BY t.id, s.slot;
```

**Required MongoDB query:**

```javascript
db.getSiblingDB("visitpilot").turns.find({human_required: true})
```

See [saved mock document](docs/mongo-example.json) and [human escalation query](docs/human.js).

<details>
<summary><strong>Live database inspector</strong></summary>

![PostgreSQL and MongoDB direct-query inspector](docs/screenshots/database.png)
<sub>Actual native DB validation capture from the earlier build, with two persisted turns and zero duplicate technician windows.</sub>

The desktop launcher refreshes `live/SQL.json` and `live/MongoDB.json` approximately every two seconds. These are inspection snapshots and stay local. The earlier runtime log is [here](docs/evidence/prior-native-runtime.txt).

</details>

## Validation and observability

| Case | Expected route in the recovery build |
|---|---|
| 1 · presses 7 | Invalid key recorded; repeat menu |
| 2 · no answer | Retry; retain unconfirmed reservation |
| 3 · confirms then unavailable | Clarify cancellation or move; withhold dispatch |
| 4 · sometime after lunch | Ask for a specific time |
| 5 · full slot | Offer eligible alternatives |
| 6 · burning smell | Urgent human handoff |
| 7 · unknown total repair cost | No invented quote; queue a question |
| 8 · do not call again | Suppress calls; non-call review |

The conversation recovery snapshot passed **127 automated tests** in SQLite and all **8 mandatory scenarios**. The earlier Interview Edition passed **118 tests** separately with native PostgreSQL + MongoDB. See [validation details and captured evidence](docs/validation.md) for build-specific scope and the [Call insights capture](docs/screenshots/insights.png).

```powershell
.\.venv\Scripts\python.exe scenario_check.py
.\.venv\Scripts\python.exe -m pytest -q
```

Do not set `TEST_DATABASE_URL` or `TEST_MONGO_URL` to a live application database. The eight-case command uses a temporary isolated SQLite campaign. For safely isolated native test configuration see the validation guide.

**LangSmith:** [trace evidence and generation instructions](docs/traces/README.md). `trace_demo.py` rehearses a successful confirmation and a deliberate schema validation failure. Hosted run links require an authorized LangSmith account.

**Fine-tuning dataset:** [training.jsonl](training.jsonl) includes 10 bilingual input/output examples. No training is required or claimed.

## Integration design

[**Open the one-page integration PDF**](docs/Integration.pdf)

![Booking-platform integration boundary](docs/diagrams/integration.svg)

The proposed production adapter uses authenticated booking APIs, signed telephony/booking webhooks, idempotent events and explicit failure handling. The implemented local API routes are separated from planned external integration. See [API and failure notes](docs/integration.md).

See the [submission preparation check](docs/submission-check.md) for this folder's source fingerprint and local test status.

## Repository map

| Area | Key files |
|---|---|
| API and operator UI | `main.py`, `operations.py`, `static/` |
| Agents and recovery | `workflow.py`, `language.py`, `recovery.py`, `speech_fields.py` |
| Voice providers | `providers.py`, `local_voice.py`, `winmic.py` |
| Storage and startup | `storedb.py`, `schema.sql`, `launch.py`, `native_db.py` |
| Evaluation and traces | `tests/`, `scenario_check.py`, `trace_demo.py`, `training.jsonl` |
| Deliverables | `docs/`, `demo/` |

For the interview, start with the demo video and the agent flow, then show a real turn causing a database change. Keep the app bound to localhost and use mock data. Physical microphone quality, cloud limits and hosted trace permissions depend on the target environment.

---

**Shreyash Shrikant Nimbhorkar** · AI/ML Intern Assignment · [GitHub](https://github.com/ShreyashN16)
