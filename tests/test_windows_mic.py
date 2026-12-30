from array import array
import asyncio, sys
from types import SimpleNamespace
import pytest
from fastapi import WebSocketDisconnect
import winmic as w


def test_second_channel_not_muted():
    samples = array("f", [0, 0.5, 0, -0.5])
    assert list(w.mono(samples.tobytes(), 2)) == [0.5, -0.5]


def test_opposing_channels_do_not_cancel():
    assert max(w.mono(array("f", [1, -1, -1, 1]).tobytes(), 2)) == 1


def test_filter_virtual_inputs(monkeypatch):
    monkeypatch.setattr(w, "enabled", True)

    def device(n, channels):
        return dict(
            hostapi=0, name=n, max_input_channels=channels, default_samplerate=48000
        )

    monkeypatch.setitem(
        sys.modules,
        "sounddevice",
        SimpleNamespace(
            query_hostapis=lambda: [
                dict(name="Windows WASAPI", default_input_device=2)
            ],
            query_devices=lambda: [
                device("Speaker", 0),
                device("Stereo Mix", 2),
                device("Mic", 2),
            ],
        ),
    )
    inputs = w.enumerate_inputs()
    assert len(inputs) == 1 and inputs[0]["label"] == "Mic" and inputs[0]["default"]


def test_release_on_disconnect(monkeypatch):
    closed = []

    def start(device, notify):
        notify(array("f", [0.25]))
        return SimpleNamespace(close=lambda: closed.append(1))

    monkeypatch.setattr(w, "start_device", start)

    class Connection:
        async def send_json(self, data):
            pass

        async def send_bytes(self, data):
            raise WebSocketDisconnect()

    with pytest.raises(WebSocketDisconnect):
        asyncio.run(w.capture(Connection(), {"index": 1}))
    assert closed == [1]


def test_cross_origin_cannot_open(monkeypatch):
    monkeypatch.setattr(w, "enabled", True)

    class Foreign:
        headers = {"origin": "https://example.org"}

        async def close(self, code):
            self.code = code

    client = Foreign()
    asyncio.run(w.windows_audio(client))
    assert client.code == 1008


def test_native_rate_and_channel_retry(monkeypatch):
    attempted = []

    def open_stream(**options):
        attempted.append((options["samplerate"], options["channels"]))
        if options["channels"] == 2:
            raise OSError()
        return SimpleNamespace(start=lambda: None)

    monkeypatch.setitem(
        sys.modules, "sounddevice", SimpleNamespace(RawInputStream=open_stream)
    )
    w.start_device(dict(index=1, channels=2, rate=44100), lambda data: None)
    assert attempted == [(44100, 2), (44100, 1)]


def test_reuse_pause_and_disconnect(monkeypatch):
    packets = []
    closed = []

    def start(device, notify):
        packets.append(notify)
        return SimpleNamespace(close=lambda: closed.append(True))

    monkeypatch.setattr(w, "start_device", start)

    async def run():
        received = []

        class Session:
            async def send_json(self, data):
                pass

            async def send_bytes(self, data):
                received.append(data)

            async def receive_text(self):
                return await actions.__anext__()

        async def sequence():
            yield "pause"
            packets[0](array("f", [0.2]))
            await asyncio.sleep(0.02)
            yield "resume"
            packets[0](array("f", [0.5]))
            await asyncio.sleep(0.02)
            raise WebSocketDisconnect()

        actions = sequence()
        await asyncio.wait_for(w.capture(Session(), {"index": 0}, True), 2)
        assert received == [array("f", [0.5]).tobytes()]

    asyncio.run(run())
    assert len(packets) == len(closed) == 1
