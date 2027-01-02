"""On the Deck, run from the checkout: .venv/bin/python tools/probe_camera.py

Reads the existing DeckDrive config; never saves or prints connection details.
Bitrate is an estimate of video payload over five seconds of source timestamps,
not network overhead. Null means unavailable. Exit 1 means a probe failed.
"""
import contextlib
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deckdrive.camera_backend import CameraConfig
from deckdrive.camera_storage import CameraStorage
from deckdrive.core import config_path


@contextlib.contextmanager
def quiet_native_output():
    """FFmpeg errors may contain the full URL, including the saved password."""
    sys.stdout.flush()
    sys.stderr.flush()
    saved = [os.dup(1), os.dup(2)]
    try:
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), 1)
            os.dup2(sink.fileno(), 2)
            yield
    finally:
        for target, original in zip((1, 2), saved):
            os.dup2(original, target)
            os.close(original)


def probe(av, config):
    result = dict(width=None, height=None, frame_rate=None, codec=None,
                  bitrate_bps_estimate=None, audio_exists=None, audio_tracks=None)
    try:
        with av.open(config.url(), timeout=(5.0, 3.0),
                     options={"rtsp_transport": "tcp"}) as container:
            video = container.streams.video[0]
            codec = video.codec_context
            rate = video.average_rate or video.base_rate
            result.update(width=codec.width or None, height=codec.height or None,
                          frame_rate=float(rate) if rate else None, codec=codec.name,
                          audio_exists=bool(container.streams.audio),
                          audio_tracks=[dict(codec=s.codec_context.name,
                                             sample_rate=s.codec_context.sample_rate,
                                             channels=s.codec_context.channels)
                                        for s in container.streams.audio])
            first = None
            payload = 0
            deadline = time.monotonic() + 10
            for packet in container.demux(video):
                if time.monotonic() >= deadline:
                    break
                if packet.dts is None or packet.time_base is None or not packet.size:
                    continue
                timestamp = float(packet.dts * packet.time_base)
                if first is None:
                    first = timestamp
                elapsed = timestamp - first
                if elapsed >= 5:
                    result["bitrate_bps_estimate"] = round(payload * 8 / elapsed)
                    break
                payload += packet.size
            return result, result["bitrate_bps_estimate"] is not None
    except Exception:
        # Never print exception text: PyAV may include the authenticated URL.
        return result, False


def main():
    results = {}
    success = True
    with quiet_native_output():
        try:
            import av
            av.logging.set_level(av.logging.PANIC)
            directory = config_path().parent
            address = json.loads((directory / "camera.json").read_text(encoding="utf-8"))["host"]
            username, password = CameraStorage(directory).load_login()
            for stream in ("stream1", "stream2"):
                results[stream], ok = probe(av, CameraConfig(address, username, password, stream))
                success = success and ok
        except (Exception, KeyboardInterrupt):
            success = False
    for stream in ("stream1", "stream2"):
        results.setdefault(stream, dict(width=None, height=None, frame_rate=None,
                                        codec=None, bitrate_bps_estimate=None,
                                        audio_exists=None, audio_tracks=None))
    print(json.dumps(results, indent=2))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
