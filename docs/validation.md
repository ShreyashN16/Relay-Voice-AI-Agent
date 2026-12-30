# Validation and assignment coverage

## Captured test evidence

| Build / environment | Recorded result | Evidence |
|---|---|---|
| Conversation recovery patch, Python 3.12, SQLite | 127 passed, one third-party deprecation warning | [pytest](evidence/conversation-pytest.txt) |
| Conversation recovery patch, isolated SQLite scenario suite | 8/8 passed | [raw JSON](evidence/assignment-cases.json) |
| Conversation recovery patch, Chromium text workflow | Unknown question queued, confirmation continued, question resolved | [browser log](evidence/conversation-browser.txt) |
| Earlier Interview Edition, PostgreSQL and MongoDB | 118 passed, one third-party deprecation warning | [native pytest](evidence/prior-native-pytest.txt) |
| Earlier Interview Edition, native API runtime | PostgreSQL/MongoDB queries, two response rows, two documents, zero duplicate slots and zero pending writes | [runtime output](evidence/prior-native-runtime.txt) |

The 127-case suite updates earlier test expectations for the new recovery policy. It adds tests for repeated misunderstandings, alternative selection, a date change, urgent overrides, question follow-up and bounded intent classification. Model-assisted inference is mocked in unit tests. Hosted providers, Windows physical microphone and the latest patch against both native databases were not verified by these captured runs.

## Mandatory cases

| # | Customer input | Observed result | Decision reason |
|---|---|---|---|
| 1 | Presses 7 | Invalid | Wrong key recorded |
| 2 | No answer | Retry | No answer, original reservation retained |
| 3 | Presses 1 then “Actually, I will not be home” | Clarify | Customer unavailable, hold dispatch |
| 4 | “Come sometime after lunch, maybe” | Clarify | Ambiguous time |
| 5 | Requests 9–11 when all matching technicians are busy | Alternatives | Requested slot already allotted, booking avoided |
| 6 | “There is a burning smell” | Urgent | Safety concern, dispatch blocked |
| 7 | “How much will the repair cost?” | Follow-up | Question queued separately; `human_required=true` |
| 8 | “Do not call me again” | Opted out | Calls suppressed; non-call review |

The executable scenario check also checks saved response counts and absence of duplicate technician slots.

## Reproduce safely

Use the repository's own Python environment. Run from the repository root.

```powershell
.\.venv\Scripts\python.exe scenario_check.py
.\.venv\Scripts\python.exe -m pytest -q
```

The test suite resets its test database. By default, that is `data/tests.db`, separate from the local application's `data/demo.db`. Unset inherited `TEST_DATABASE_URL` and `TEST_MONGO_URL` unless intentionally using fresh disposable database instances. Use a separate PostgreSQL database and a separate disposable MongoDB server for native integration tests. Never point these variables at your running campaign. The tests disable live LLM keys; disable LangSmith tracing during isolated tests.

For a live native check, launch `START_WITH_DATABASES.bat`, then run `CHECK_RUNNING.bat`. This checks the running session and invokes the isolated eight-case suite. Use `CHECK_SERVICES.bat` to probe configured providers with a synthetic speech clip. Review the actual microphone transcript before accepting any details.

## Assignment deliverables

| Requirement | Evidence or location |
|---|---|
| Three agents, state, conditional routing, human handoff | [workflow.py](../workflow.py), [agent-flow.svg](diagrams/agent-flow.svg) |
| LangChain structured output | [language.py](../language.py), [providers.py](../providers.py) |
| FAQ and price RAG | [language.py](../language.py) (P1, P2, F1, F2) |
| PostgreSQL schema, query, unique slot | [schema.sql](../schema.sql), [schedule.sql](schedule.sql) |
| MongoDB sample document and query | [mongo-example.json](mongo-example.json), [human.js](human.js) |
| Eight cases | [assignment-cases.json](evidence/assignment-cases.json) |
| 10 training examples | [training.jsonl](../training.jsonl) |
| Integration page | [Integration.pdf](Integration.pdf) |
| Three-minute demo | [demo folder](../demo/) |
| One successful and one failed hosted LangSmith trace | [trace instructions and real link status](traces/README.md) |

Use only the verified status of the target environment in your interview. Do not present local rehearsal logs as hosted traces.
