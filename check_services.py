"""Opt-in smoke tests with fictional data only. Report no request bodies or tokens."""

import os, time
from dotenv import load_dotenv

load_dotenv()
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
import providers as p
import httpx
from pathlib import Path
from language import Facts, prompt


def probe(label, configured, fn):
    if not configured:
        print(label, "SKIPPED - missing or malformed local key")
        return
    start = time.perf_counter()
    try:
        result = fn()
        print(label, result, round((time.perf_counter() - start) * 1000), "ms")
    except httpx.HTTPStatusError as exc:
        print(
            label,
            "HTTP",
            exc.response.status_code,
            "- check service access, model, rate limit and account",
        )
    except Exception as exc:
        print(label, type(exc).__name__)


def speech(name):
    os.environ["STT_FIRST"] = name.lower()
    other = "Gnani" if name == "Groq" else "Groq"
    p.health[other, "mic"] = {"until": float("inf"), "label": "excluded"}
    p.health.pop((name, "mic"), None)
    result = p._recognize(Path("docs/mock-speech.wav").read_bytes())
    if result["provider"] != name:
        return (
            p.health.get((name, "mic"), {}).get("label", "Unavailable")
            + " - fallback used"
        )
    return "Transcript of mock clip: " + result["text"][:120]


def llm(name):
    facts = p.parse(
        name,
        prompt,
        Facts,
        {"utterance": "The latch keeps popping open", "prior": '{"ask":"problem"}'},
    )
    return "Parsed problem" if facts.problem else "Valid JSON, symptom missing"


def tracing():
    response = httpx.get(
        "https://api.smith.langchain.com/sessions",
        headers={"x-api-key": p.key("LangSmith")},
        params={"limit": 1},
        timeout=6,
    )
    response.raise_for_status()
    return "Project list accessible. Use trace_demo.py to test ingestion."


if __name__ == "__main__":
    for n in ("Groq", "Gemini"):
        probe(n + " chat", p.key(n), lambda: llm(n))
    for n in ("Groq", "Gnani"):
        probe(n + " speech", p.key(n), lambda: speech(n))
    probe(
        "Gnani playback",
        p.key("Gnani"),
        lambda: (
            "Received WAV"
            if p.synthesize("Your mock visit is confirmed.", False)
            else "No sound"
        ),
    )
    probe("LangSmith US", p.key("LangSmith"), tracing)
