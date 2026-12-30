"""Offline recognition for short mono PCM clips. Model files stay on this device."""

import io, json, wave, threading
from pathlib import Path
from functools import lru_cache

lock = threading.Lock()


def model_dir(hi):
    return (
        Path(__file__).parent
        / "models"
        / ("vosk-model-small-hi-0.22" if hi else "vosk-model-small-en-in-0.4")
    )


def installed(hi=False):
    return (model_dir(hi) / "am/final.mdl").exists()


@lru_cache(maxsize=2)
def model(hi):
    import vosk

    vosk.SetLogLevel(-1)
    return vosk.Model(str(model_dir(hi)))


def transcribe(audio, hi):
    from vosk import KaldiRecognizer

    with wave.open(io.BytesIO(audio), "rb") as clip:
        if (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) != (
            16000,
            1,
            2,
        ):
            raise ValueError("Expected mono 16k PCM")
        raw = clip.readframes(clip.getnframes())
    # Short menu commands stay on Vosk. Always review longer offline transcripts.
    if len(raw) >= 32000*2:
        try:
            words = long_reply(raw, hi)
            if words:
                return {"provider":"Whisper local","text":words,"review":True}
        except Exception:
            # Optional engine failure must leave the bundled recognizer usable.
            pass
    with lock:
        recognizer = KaldiRecognizer(model(hi), 16000)
    recognizer.SetWords(True)
    recognizer.AcceptWaveform(raw)
    result = json.loads(recognizer.FinalResult())
    words = result.get("result", [])
    conf = sum(w["conf"] for w in words) / max(1, len(words))
    text = result.get("text", "").strip()
    # High word confidence can still hide a missed symptom or incorrect place.
    command = text.casefold() in {
        "one",
        "three",
        "yes",
        "no",
        "हाँ",
        "हां",
        "नहीं",
        "एक",
        "तीन",
        "confirm",
        "correct",
    }
    return {
        "provider": "Vosk",
        "text": result.get("text", "").strip() if conf >= 0.48 else "",
        "review": conf < 0.80 or not command,
    }


@lru_cache(maxsize=1)
def whisper_engine():
    from install_speech import verified, DEST
    if not verified(DEST):
        return None
    try:
        from pywhispercpp.model import Model
        return Model(str(DEST), n_threads=4, no_context=True, print_progress=False,
                     print_realtime=False,context_params={"use_gpu":False})
    except (ImportError, OSError, RuntimeError):
        return None


whisper_lock = threading.Lock()


def long_reply(raw, hi):
    with whisper_lock:
        engine = whisper_engine()
        if engine is None:
            return None
        import numpy as np
        samples=np.frombuffer(raw,dtype="<i2").astype("float32") / 32768.0
        segments=engine.transcribe(samples,language="hi" if hi else "en")
        return " ".join(s.text.strip() for s in segments).strip()
