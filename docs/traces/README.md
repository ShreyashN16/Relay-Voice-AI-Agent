# LangSmith trace evidence

| Required trace | Status |
|---|---|
| Successful confirmation | Hosted link pending — generate and verify using the steps below. |
| Failed structured-output validation | Hosted link pending — generate and verify using the steps below. |

The included [local trace rehearsal](../evidence/trace-rehearsal.txt) shows a confirmed mock booking and an expected Pydantic validation error for slot 99. It is a local execution log, not a hosted LangSmith trace link.

## Generate actual hosted runs

1. Start the app once so its local runtime directory exists. Ensure only mock data is being used.
2. Run `SETUP_KEYS.bat` and configure a valid LangSmith API key. In the private `.env`, set `LANGSMITH_TRACING=true` and `LANGSMITH_PROJECT=Relay`. Check project linkage and key permissions with `CHECK_SERVICES.bat`.
3. From the repository root, run:

   ```powershell
   .\.venv\Scripts\python.exe trace_demo.py
   ```

4. In your LangSmith project, verify both run names, **Relay • successful confirmation** and **Relay • invalid model output (fault injection)**. The second run intentionally fails schema validation. Verify the actual hosted failure status.
5. Copy the two shareable run URLs and replace the status cells at the top of this file. Use only consenting or fictional inputs before sharing runs. Do not expose API keys or publish private customer data.

A 403 or quota error means trace upload is not verified. Fix the account/project/endpoint permissions before claiming the requirement is complete.
