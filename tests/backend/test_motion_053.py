"""Version and video clip regressions introduced in Pixelscroll 0.5.3."""
import json
from pathlib import Path

from PIL import Image

from app.config import APP_VERSION
from app.pipelines import assemble

ROOT = Path(__file__).resolve().parents[2]


def test_single_release_version():
    assert APP_VERSION == "0.6.4"
    assert json.loads((ROOT / "frontend/package.json").read_text())["version"] == APP_VERSION
    assert f'#define AppVersion "{APP_VERSION}"' in (ROOT / "installer/pixelscroll.iss").read_text()


def test_ken_burns_continues_into_transition(monkeypatch, tmp_path):
    image = tmp_path / "scene.png"
    Image.new("RGB", (640, 400), (90, 20, 10)).save(image)
    output = tmp_path / "clip.mp4"
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        output.write_bytes(b"0" * 1001)

    monkeypatch.setattr(assemble, "get_ffmpeg_executable", lambda: "ffmpeg")
    monkeypatch.setattr(assemble, "_run", fake_run)
    assemble._render_clip(image, output, body_frames=65, tail_frames=21,
                          settings={"video_zoom": 0.12, "framing": "fit"}, seed="scene-1")
    command = commands[0]
    assert command[command.index("-frames:v") + 1] == "86"
    filter_text = command[command.index("-filter_complex") + 1]
    assert "perspective=" in filter_text
    assert "eval=frame:interpolation=cubic" in filter_text
    assert "zoompan=" not in filter_text
    assert "cos(PI*" not in filter_text
    assert "format=yuv444p" in filter_text
    assert "x0='W*(" in filter_text
    assert "tpad=" not in filter_text
    assert "trim=" not in filter_text


def test_portrait_page_scroll_continues_into_transition(monkeypatch, tmp_path):
    image = tmp_path / "tall.png"
    Image.new("RGB", (400, 800), (90, 20, 10)).save(image)
    output = tmp_path / "clip.mp4"
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        output.write_bytes(b"0" * 1001)

    monkeypatch.setattr(assemble, "get_ffmpeg_executable", lambda: "ffmpeg")
    monkeypatch.setattr(assemble, "_run", fake_run)
    assemble._render_clip(image, output, body_frames=50, tail_frames=21,
                          settings={"video_zoom": 0.12, "framing": "fit"}, seed="scene-1", portrait_scroll=True)
    command = commands[0]
    vf = command[command.index("-vf") + 1]
    assert "cos(PI*" not in vf and "tpad=" not in vf
    assert command[command.index("-frames:v") + 1] == "71"
