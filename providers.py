"""Pooled, bounded provider calls. Never return provider payloads or credentials in errors."""

import os, time
from functools import lru_cache
import httpx
from langchain_core.runnables import RunnableLambda
from langchain_core.output_parsers import PydanticOutputParser
from langsmith import traceable
from dotenv import load_dotenv
from speech_fields import meaningful

load_dotenv()

client = httpx.Client(
    limits=httpx.Limits(max_keepalive_connections=12, keepalive_expiry=45)
)
models = {
    "Groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-20b"),
    "Gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-3.1-flash-lite",
    ),
}
health = {}


def key(name):
    value = os.getenv(name.upper() + "_API_KEY", "").strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    if (
        not value.isascii()
        or not value.isprintable()
        or any(c.isspace() for c in value)
        or value.lower() == "bearer"
    ):
        return ""
    return value


def available(name, task):
    return bool(key(name)) and time.monotonic() > health.get((name, task), {}).get(
        "until", 0
    )


def mark(name, task, exc=None):
    label = (
        "OK"
        if exc is None
        else "HTTP " + str(exc.response.status_code)
        if isinstance(exc, httpx.HTTPStatusError)
        else type(exc).__name__
    )
    health[name, task] = dict(
        label=label, until=0 if exc is None else time.monotonic() + 15
    )


def info():
    return {
        n: {
            "configured": bool(key(n)),
            "checks": {t: v["label"] for (p, t), v in list(health.items()) if p == n},
        }
        for n in ["Gnani", "Groq", "Gemini"]
    }


def chat(name, prompt_value):
    if not key(name):
        raise ValueError("Missing or malformed provider key")
    base, default = models[name]
    model = os.getenv(name.upper() + "_MODEL") or default
    if model == "llama-3.3-70b-versatile":
        model = default
    r = client.post(
        base + "/chat/completions",
        headers={"Authorization": "Bearer " + key(name)},
        json={
            "model": model,
            **(
                {"reasoning_effort": "low", "reasoning_format": "hidden"}
                if name == "Groq" and model.startswith("openai/gpt-oss")
                else {}
            ),
            "messages": [
                {
                    "role": "system" if m.type == "system" else "user",
                    "content": m.content,
                }
                for m in prompt_value.to_messages()
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "max_tokens": 700,
        },
        timeout=httpx.Timeout(3.2, connect=2.0),
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def parse(name, prompt, schema, inputs):
    chain = (
        prompt
        | RunnableLambda(lambda p: chat(name, p), name=name + " JSON")
        | PydanticOutputParser(pydantic_object=schema)
    )
    return chain.invoke(inputs)


@lru_cache(maxsize=48)
def synthesize(text, hi):
    try:
        r = client.post(
            "https://api.vachana.ai/api/v1/tts/inference",
            headers={"X-API-Key-ID": key("Gnani")},
            json={
                "text": text,
                "voice": os.getenv("GNANI_VOICE") or "Shivani",
                "model": "timbre-v3.0",
                "language": "hi-IN" if hi else "en-IN",
                "audio_config": {"sample_rate": 24000, "container": "wav"},
            },
            timeout=httpx.Timeout(10, connect=4),
        )
        r.raise_for_status()
        if not r.content.startswith(b"RIFF"):
            raise ValueError("Invalid WAV")
        mark("Gnani", "speaker")
        return r.content
    except Exception as e:
        mark("Gnani", "speaker", e)
        raise


def _recognize(audio, hi=False, local=False):
    order = (
        ["Groq", "Gnani"]
        if os.getenv("STT_FIRST", "groq").lower() == "groq"
        else ["Gnani", "Groq"]
    )
    import local_voice

    for n in [] if local else order:
        if not available(n, "mic"):
            continue
        try:
            wav = ("turn.wav", audio, "audio/wav")
            if n == "Gnani":
                r = client.post(
                    "https://api.vachana.ai/stt/v3",
                    headers={"X-API-Key-ID": key(n)},
                    files={"audio_file": wav},
                    data={"model": "prisma-v3.0", "language_code": "hi-IN,en-IN"},
                    timeout=httpx.Timeout(4.5, connect=3.0),
                )
            else:
                r = client.post(
                    models[n][0] + "/audio/transcriptions",
                    headers={"Authorization": "Bearer " + key(n)},
                    files={"file": wav},
                    data={
                        "model": "whisper-large-v3-turbo",
                        "language": "hi" if hi else "en",
                        "temperature": "0",
                        "prompt": ("घरेलू उपकरण की मरम्मत। तारीख, समय और पता।" if hi else
                                   "Appliance repair appointment. Keep dates, times and place names verbatim."),
                    },
                    timeout=httpx.Timeout(4.5, connect=3.0),
                )
            r.raise_for_status()
            t = r.json()["transcript" if n == "Gnani" else "text"].strip()
            mark(n, "mic")
            if t.casefold().strip(" .!।") in {"thank you", "thanks", "धन्यवाद"}:
                return {"text": t, "provider": n, "review": True}
            if meaningful(t) and t.lower().strip(" .!") not in {
                "thank you for watching",
                "thanks for watching",
                "[music]",
                "[blank_audio]",
                "[silence]",
                "you",
                "bye",
            }:
                return {"text": t, "provider": n}
            # Silence is not a service error. Do not retry empty audio across providers
            # for punctuation-only recognition artifacts.
            if t and not any(c.isalnum() for c in t):
                return {"text": "", "provider": n}
        except Exception as e:
            mark(n, "mic", e)
    if local_voice.installed(hi):
        try:
            return local_voice.transcribe(audio, hi)
        except Exception:
            pass
    raise RuntimeError("No working transcription provider")


# Slow networks must not block the microphone indefinitely. Keep at most two
# simultaneous cloud jobs. The local engine never contacts a service.
from concurrent.futures import ThreadPoolExecutor, TimeoutError as JobTimeout

recognition_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="relay-asr")
local_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="relay-local")


def recognize(audio, hi=False, local=False):
    import local_voice

    if (
        local
        or not local_voice.installed(hi)
        or not any(available(n, "mic") for n in ["Groq", "Gnani"])
    ):
        return _recognize(audio, hi, local)
    task = recognition_pool.submit(_recognize, audio, hi, False)
    try:
        return task.result(timeout=1.15)
    except JobTimeout:
        try:
            local_job = local_pool.submit(local_voice.transcribe, audio, hi)
            from concurrent.futures import wait, FIRST_COMPLETED

            wait([task, local_job], timeout=3, return_when=FIRST_COMPLETED)
            if task.done():
                local_job.cancel()
                return task.result()
            fallback = local_job.result(timeout=0)
            if task.done():
                return task.result()
            if fallback["text"]:
                return fallback
        except Exception:
            pass
        try:
            return task.result(timeout=3)
        except JobTimeout:
            raise RuntimeError("Transcription timed out")
