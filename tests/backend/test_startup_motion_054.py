"""Safety checks for first-launch handling and stable camera movement."""
from pathlib import Path
from PIL import Image
from app.pipelines import assemble
import desktop


def test_camera_is_not_static_when_enabled_and_short_clips_are_capped():
    assert assemble._motion_strength(0, 120) == 0
    low = assemble._motion_strength(.05, 120)
    high = assemble._motion_strength(.12, 120)
    assert .02 < low < .05
    assert low < high < .08
    assert assemble._motion_strength(.15, 30) < .05


def test_camera_has_no_diagonal_tracking_or_cosine_freeze(monkeypatch, tmp_path):
    source = tmp_path / "image.png"
    Image.new("RGB", (720, 480), "navy").save(source)
    output = tmp_path / "clip.mp4"
    seen = []
    monkeypatch.setattr(assemble, "get_ffmpeg_executable", lambda: "ffmpeg")
    def capture(command, **kwargs):
        seen.append(command)
        output.write_bytes(b"x"*1001)
    monkeypatch.setattr(assemble, "_run", capture)
    assemble._render_clip(source, output, 90, 20, {"video_zoom": .05, "framing": "fill"}, "foo")
    graph = seen[0][seen[0].index("-filter_complex")+1]
    assert "perspective=" in graph
    assert "cos(" not in graph
    assert "x0='W*(" in graph
    assert "y0='H*(" in graph
    assert "interpolation=cubic" in graph
    assert "tpad" not in graph


def test_api_preflight_can_retry_transient_failures(monkeypatch):
    calls = []
    class FakeResponse:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self): return b'[]' if len(calls) > 1 else b'{}'
    def maybe_fails(url, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise OSError("Transient startup lock")
        return FakeResponse()
    monkeypatch.setattr(desktop.urllib.request, 'urlopen', maybe_fails)
    assert desktop._wait_for_api_ready(timeout=0.4, interval=0.001)[0]
    assert len(calls) == 3
    assert not any(url.endswith("/api/system/runtime") for url in calls)


def test_api_preflight_surfaces_persistent_errors(monkeypatch):
    def always_fails(*args, **kwargs):
        raise OSError("database unavailable")
    monkeypatch.setattr(desktop.urllib.request, 'urlopen', always_fails)
    ready, detail = desktop._wait_for_api_ready(timeout=0, interval=0)
    assert ready is False and "database unavailable" in detail
