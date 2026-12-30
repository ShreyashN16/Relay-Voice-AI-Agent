# Integration design notes

[One-page architecture diagram (PDF)](Integration.pdf)

The existing local FastAPI prototype exposes these routes. A production booking adapter would translate platform booking IDs, customer consent and scheduling events to Relay's internal visit IDs. All production authentication, webhooks and external calls are proposed only.

| Implemented local endpoint | Purpose |
|---|---|
| GET /api/availability?appliance=AC | Discover compatible open windows for tomorrow (IST) |
| POST /api/customers | Create a mock booking or join waiting list with idempotent request_id |
| POST /api/turn/{id} | Submit text, keypad or a recognized utterance with a unique event ID |
| POST /api/transcribe | Transcribe an uploaded WAV |
| POST /api/speak | Return configured synthesized speech |
| GET /api/state | Read campaign and turn history |
| GET /api/database-evidence | Inspect SQL rows and Mongo documents independently |
| POST /api/sync | Retry pending Mongo writes |
| POST /api/questions/{visit}/{qid}/resolve | Mark a queued service question answered |

## Proposed production interface

- Booking platform → Relay: authenticated import of visits, customer consent, technician skills and time windows. Persist external booking IDs alongside the internal keys; retain event IDs for deduplication.
- Telephony → Relay: verify signed `call.started`, `call.answered`, `dtmf.received`, `transcript.final`, `call.no_answer` webhooks before processing. Use consent, call correlation, retries and suppression state.
- Relay → booking platform: signed `visit.confirmed`, `visit.cancelled`, `visit.rescheduled`, `review.required` events, with event ID, external visit ID, UTC timestamp, new slot and reason. Deliver from a durable webhook outbox. Duplicate delivery must not duplicate the booking.
- A real implementation would add authorized operators, customer identity verification, secret management, access controls, encryption, protected logs, retention rules and distributed concurrency controls.

## Failure policy

| Failure | Action |
|---|---|
| No answer/wrong key | Log it; retry under a bounded, consent-aware campaign policy |
| Slow or unavailable speech/model provider | Bounded timeout, fallback and editable/typed input; never approve absent details |
| Slot filled during confirmation | Reject conflicting write, refresh availability, keep old reservation |
| SQL transaction error | Roll back booking and response together; return retryable error |
| Mongo unavailable | Keep SQL event unsynced; replay with same event ID |
| Duplicate or out-of-order webhook (proposed) | Verify event ID and state revision before applying; acknowledge repeats |
| Urgent report or opt-out | Suppress inappropriate dispatch/calls and route for operator handling |
| Unknown service price | Abstain, queue verified follow-up; allow ordinary scheduling to continue |

Existing native database storage and the unique constraint are implemented. This design is not a claim of production deployment, external voice calling or secure multi-user operation.
