"""Windows desktop audio transport. Only enabled by the loopback launcher."""

import asyncio
import os
import sys
import time
from array import array
from contextlib import ExitStack
from math import sqrt

from fastapi.responses import PlainTextResponse
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()
enabled = sys.platform == "win32" and os.environ.get("RELAY_DESKTOP") == "1"
desktop_host = "127.0.0.1:" + str(int(os.environ.get("RELAY_PORT","8046")))
origin = "http://" + desktop_host


@router.get("/api/desktop-id", include_in_schema=False)
def desktop_id():
    return PlainTextResponse(os.getenv("RELAY_INSTANCE", ""), headers={"Cache-Control":"no-store"})


def enumerate_inputs():
    if not enabled:
        return []
    import sounddevice as sd

    hosts = sd.query_hostapis()
    result = []
    for i, item in enumerate(sd.query_devices()):
        host = hosts[item["hostapi"]]
        api = host["name"].replace("Windows ", "")
        label = item["name"]
        if not item["max_input_channels"] or api not in [
            "WASAPI",
            "MME",
            "DirectSound",
        ]:
            continue
        if any(
            s in label.lower()
            for s in [
                "stereo mix",
                "loopback",
                "what u hear",
                "sound mapper",
                "primary sound capture",
            ]
        ):
            continue
        result.append(
            dict(
                index=i,
                label=label,
                api=api,
                rate=int(item["default_samplerate"]),
                channels=min(item["max_input_channels"], 2),
                default=i == host["default_input_device"],
            )
        )
    return sorted(
        result,
        key=lambda d: (
            ["WASAPI", "MME", "DirectSound"].index(d["api"]),
            not d["default"],
            d["index"],
        ),
    )


@router.get("/api/inputs")
def inputs():
    try:
        return {"enabled": enabled, "devices": enumerate_inputs()}
    except Exception:
        return {
            "enabled": enabled,
            "devices": [],
            "error": "Windows audio could not be initialized. Check desktop microphone access and restart.",
        }


def mono(samples, channels):
    audio = array("f", samples)
    if channels == 1:
        return audio
    return max(
        (audio[ch::channels] for ch in range(channels)),
        key=lambda a: sum(v * v for v in a),
    )


def start_device(device, notify):
    import sounddevice as sd

    for count in dict.fromkeys((device["channels"], 1)):
        stream = None
        try:

            def callback(data, frames, timing, status, n=count):
                notify(mono(bytes(data), n))

            stream = sd.RawInputStream(
                device=device["index"],
                samplerate=device["rate"],
                blocksize=max(160, int(device["rate"] * 0.032)),
                channels=count,
                callback=callback,
                dtype="float32",
            )
            stream.start()
            return stream
        except Exception:
            if stream is not None:
                stream.close()
    raise OSError("Input unavailable")


def candidate_set(devices):
    # Probe one backend per physical endpoint first.
    for api in ("WASAPI", "MME", "DirectSound"):
        group = [d for d in devices if d["api"] == api]
        if group:
            return group[:8]
    return []


async def scan(ws, devices):
    levels = {}

    def update(index, audio):
        if len(audio):
            # Retain only levels. No recordings or transcription during discovery.
            levels[index] = sqrt(sum(v * v for v in audio) / len(audio))

    with ExitStack() as stack:
        opened = []
        for d in candidate_set(devices):
            try:
                stream = await asyncio.to_thread(
                    start_device, d, lambda a, i=d["index"]: update(i, a)
                )
                stack.callback(stream.close)
                opened.append(d)
            except OSError:
                continue
        if not opened:
            raise OSError("No input available")
        await ws.send_json({"opened": opened})
        for _ in range(45):
            await asyncio.sleep(0.1)
            await ws.send_json({"levels": levels.copy()})
    await ws.send_json({"done": True})


async def capture(ws, d, persistent=False):
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=16)

    paused = False

    async def controls():
        nonlocal paused
        try:
            while True:
                paused = await ws.receive_text() != "resume"
        finally:
            enqueue(None)

    def enqueue(data):
        if paused and data is not None:
            return
        if queue.full():
            queue.get_nowait()
        queue.put_nowait(data)

    stream = await asyncio.to_thread(
        start_device, d, lambda a: loop.call_soon_threadsafe(enqueue, a.tobytes())
    )
    task = asyncio.create_task(controls()) if persistent else None
    try:
        await ws.send_json({"ready": d})
        deadline = time.monotonic() + (300 if persistent else 35)
        while time.monotonic() < deadline:
            try:
                data = await asyncio.wait_for(queue.get(), timeout=3)
            except TimeoutError:
                if paused:
                    continue
                raise
            if data is None:
                break
            if not paused:
                await ws.send_bytes(data)
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await asyncio.to_thread(stream.close)


@router.websocket("/api/windows-audio")
async def windows_audio(ws: WebSocket):
    if (
        not enabled
        or ws.headers.get("origin") != origin
        or ws.headers.get("host") != desktop_host
        or ws.client.host != "127.0.0.1"
    ):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        msg = await asyncio.wait_for(ws.receive_json(), timeout=4)
        devices = await asyncio.to_thread(enumerate_inputs)
        if msg.get("action") == "scan":
            await scan(ws, devices)
        else:
            selected = next(
                (d for d in devices if d["index"] == msg.get("index")), None
            )
            if selected is None:
                raise OSError("Choose a valid device")
            await capture(ws, selected, msg.get("persistent") is True)
        await ws.close()
    except (WebSocketDisconnect, RuntimeError):
        return
    except (TimeoutError, OSError, ValueError):
        try:
            await ws.close(code=1011)
        except (RuntimeError, WebSocketDisconnect):
            pass
