"""Regression checks for camera-motion stutter reported in 0.5.3–0.5.6."""
from __future__ import annotations

import shutil
import statistics
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageChops, ImageStat

from app.pipelines import assemble


def test_continuous_camera_uses_fractional_coordinates(monkeypatch, tmp_path: Path):
    source = tmp_path / "scene.png"
    Image.new("RGB", (640, 360), "navy").save(source)
    target = tmp_path / "scene.mp4"
    commands = []
    monkeypatch.setattr(assemble, "get_ffmpeg_executable", lambda: "ffmpeg")
    def capture(command, **kwargs):
        commands.append(command)
        target.write_bytes(b"x" * 1100)
    monkeypatch.setattr(assemble, "_run", capture)
    assemble._render_clip(source, target, 90, 15, {"video_zoom": .05, "framing": "fill"}, "test")
    graph = commands[0][commands[0].index("-filter_complex") + 1]
    assert "zoompan" not in graph
    assert "perspective=" in graph
    assert "format=yuv444p" in graph
    assert "sense=source:eval=frame:interpolation=cubic" in graph
    assert "on/104" in graph
    assert commands[0][commands[0].index("-frames:v") + 1] == "105"
    assert "tpad=" not in graph


def test_zero_motion_does_not_resample_with_perspective(monkeypatch, tmp_path: Path):
    source = tmp_path / "scene.png"
    Image.new("RGB", (640, 360), "navy").save(source)
    target = tmp_path / "scene.mp4"
    commands = []
    monkeypatch.setattr(assemble, "get_ffmpeg_executable", lambda: "ffmpeg")
    def capture(command, **kwargs):
        commands.append(command)
        target.write_bytes(b"x" * 1100)
    monkeypatch.setattr(assemble, "_run", capture)
    assemble._render_clip(source, target, 45, 0, {"video_zoom": 0, "framing": "fill"}, "test")
    graph = commands[0][commands[0].index("-filter_complex") + 1]
    assert "perspective" not in graph
    assert "zoompan" not in graph


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg is needed for an actual motion test")
def test_real_ffmpeg_produces_smoothly_varying_frames(tmp_path: Path, monkeypatch):
    # Deliberately detailed image, where zoompan's integer-position jumps are severe.
    im = Image.new("RGB", (640, 360), (12, 25, 60))
    draw = ImageDraw.Draw(im)
    import random
    rand = random.Random(0)
    for _ in range(750):
        x, y = rand.randrange(640), rand.randrange(360)
        d = rand.randint(2, 12)
        color = (rand.randrange(30, 255), rand.randrange(30, 255), rand.randrange(30, 255))
        draw.ellipse((x, y, x + d, y + d), fill=color)
    source = tmp_path / "scene.png"
    im.save(source)
    target = tmp_path / "scene.mp4"
    monkeypatch.setattr(assemble, "get_ffmpeg_executable", lambda: shutil.which("ffmpeg"))
    # Keep production dimensions; lowering test frame count makes this inexpensive.
    assemble._render_clip(source, target, 45, 0, {"video_zoom": 0.05, "framing": "fill"}, "test")
    assert target.stat().st_size > 1000
    # Decode and reduce output so 45 full-HD frames don't bloat test memory.
    result = subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-i", str(target),
                             "-vf", "scale=320:180", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            capture_output=True, check=True)
    frame_size = 320 * 180 * 3
    assert len(result.stdout) == 45 * frame_size
    frames = [Image.frombytes("RGB", (320, 180), result.stdout[i:i + frame_size])
              for i in range(0, len(result.stdout), frame_size)]
    differences = [sum(ImageStat.Stat(ImageChops.difference(before, after)).mean) / 3
                   for before, after in zip(frames, frames[1:])]
    # No almost-frozen frame should be followed by a large jump. Video compression
    # and content can affect absolute differences, so assess consistency instead.
    assert min(differences) > 0.02
    assert statistics.pstdev(differences) / statistics.mean(differences) < 0.60
