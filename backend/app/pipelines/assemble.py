from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import wave
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from ..db import managed_connect
from ..config import get_ffmpeg_executable
from ..jobs import JobContext
from .audio import _voice_for_beat, audio_signature
from ..services import get_project

WIDTH = 1920
HEIGHT = 1080
FPS = 30
CROSSFADE_FRAMES = 15  # Exact half-second dissolve; limits ghosting.
CROSSFADE_SECONDS = CROSSFADE_FRAMES / FPS
CACHE_VERSION = "pixelscroll-v5-continuous-subpixel-camera"
JOIN_GROUP_SIZE = 20


def _settings(db_path: Path) -> dict[str, Any]:
    with managed_connect(db_path) as conn:
        return {row["key"]: json.loads(row["value"]) for row in conn.execute("SELECT key,value FROM project_settings")}


def _safe_project_file(project_dir: Path, relative: str | None) -> Path | None:
    if not relative:
        return None
    candidate = (project_dir / relative).resolve()
    if project_dir not in candidate.parents or not candidate.is_file():
        return None
    return candidate


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as audio:
        rate = audio.getframerate()
        frames = audio.getnframes()
        if rate <= 0:
            raise RuntimeError(f"Invalid WAV sample rate: {path.name}")
        return frames / rate


def _read_timeline(project: dict[str, Any], settings: dict[str, Any]) -> list[dict[str, Any]]:
    project_dir = Path(str(project["project_path"])).resolve()
    db_path = project_dir / "project.sqlite"
    with managed_connect(db_path) as conn:
        beats = conn.execute("SELECT * FROM beats ORDER BY sort_order,created_at").fetchall()
        characters = {row["id"]: row for row in conn.execute("SELECT * FROM characters").fetchall()}
        if not beats:
            raise RuntimeError("There are no beats in this project")
        groups: list[list[sqlite3.Row]] = []
        current_unit: str | None = None
        for beat in beats:
            unit_id = str(beat["image_unit_id"] or f"unassigned-{beat['id']}")
            if unit_id != current_unit:
                groups.append([])
                current_unit = unit_id
            groups[-1].append(beat)

        timeline: list[dict[str, Any]] = []
        seen_units: set[str] = set()
        for index, rows in enumerate(groups):
            lead = rows[0]
            unit_id = str(lead["image_unit_id"] or f"unassigned-{lead['id']}")
            if unit_id in seen_units:
                raise RuntimeError("A shared image group is split across the beat order. Reapply image grouping before rendering.")
            seen_units.add(unit_id)
            active = conn.execute(
                "SELECT relative_path FROM image_versions WHERE beat_id=? AND shot_index=0 AND is_active=1",
                (lead["id"],),
            ).fetchone()
            image_path = _safe_project_file(project_dir, active["relative_path"] if active else None)
            if image_path is None:
                raise RuntimeError(f"Image missing for image unit {index + 1} (beat {lead['sort_order'] + 1}). Upload an image before rendering.")

            segments: list[dict[str, Any]] = []
            unit_duration = 0.0
            for beat in rows:
                if beat["kind"] in ("intro", "outro"):
                    duration = float(beat["hold_sec"] or 4.0)
                    audio_path = None
                else:
                    audio_path = _safe_project_file(project_dir, beat["audio_path"])
                    if beat["audio_status"] != "done" or audio_path is None:
                        raise RuntimeError(f"Narration missing for beat {beat['sort_order'] + 1}. Generate narration before rendering video.")
                    voice_id, speed = _voice_for_beat(project, settings, beat, characters)
                    expected_signature = audio_signature(str(beat["text"] or "").strip(), voice_id, speed)
                    if beat["audio_sig"] != expected_signature:
                        raise RuntimeError(f"Narration is out of date for beat {beat['sort_order'] + 1}. Regenerate narration before rendering video.")
                    duration = _wav_duration(audio_path)
                if duration <= 0:
                    raise RuntimeError(f"Beat {beat['sort_order'] + 1} has an invalid duration")
                segments.append({"beat": beat, "duration": duration, "audio_path": audio_path})
                unit_duration += duration
            timeline.append({
                "unit_id": unit_id,
                "index": index + 1,
                "lead": lead,
                "rows": rows,
                "image_path": image_path,
                "segments": segments,
                "duration": unit_duration,
            })
    return timeline


def _ass_time(seconds: float) -> str:
    total_cs = max(0, int(round(seconds * 100)))
    hours, remainder = divmod(total_cs, 360000)
    minutes, remainder = divmod(remainder, 6000)
    secs, centiseconds = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centiseconds:02d}"


def _split_sentences(text: str, max_chars: int = 84) -> list[str]:
    clean = " ".join(text.replace("\r", " ").replace("\n", " ").split())
    if not clean:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", clean)
    result: list[str] = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) > max_chars:
            words = sentence.split()
            for word in words:
                candidate = f"{current} {word}".strip()
                if current and len(candidate) > max_chars:
                    result.append(current)
                    current = word
                else:
                    current = candidate
            continue
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate) > max_chars:
            result.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        result.append(current)
    return result


def _wrap_caption(text: str, line_limit: int = 44) -> str:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > line_limit:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])]
    return r"\N".join(lines)


def build_ass(timeline: list[dict[str, Any]], subtitle_size: int = 42) -> str:
    size = max(20, min(80, int(subtitle_size)))
    outline = max(2, size // 14)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{size},&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{outline},1,2,160,160,70,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    cursor = 0.0
    for unit in timeline:
        for segment in unit["segments"]:
            beat = segment["beat"]
            duration = float(segment["duration"])
            text = str(beat["text"] or "").strip()
            cues = _split_sentences(text)
            if cues:
                weights = [max(1, len(cue)) for cue in cues]
                total_weight = sum(weights)
                elapsed = 0.0
                for cue, weight in zip(cues, weights):
                    cue_duration = duration * weight / total_weight
                    start = cursor + elapsed
                    end = cursor + elapsed + cue_duration
                    safe = _wrap_caption(cue).replace("{", "(").replace("}", ")")
                    events.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{safe}")
                    elapsed += cue_duration
            cursor += duration
    return header + "\n".join(events) + "\n"


def _verify_ffmpeg(require_subtitles: bool) -> str:
    ffmpeg = get_ffmpeg_executable()
    if not ffmpeg:
        raise RuntimeError("FFmpeg is not installed. Open Settings and install the local production tools.")
    try:
        filters = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        encoders = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Pixelscroll could not inspect the FFmpeg installation") from exc
    filter_text = filters.stdout + filters.stderr
    encoder_text = encoders.stdout + encoders.stderr
    if "libx264" not in encoder_text:
        raise RuntimeError("This FFmpeg build does not include libx264. Install an FFmpeg build with H.264 encoding support.")
    if require_subtitles and not re.search(r"\bsubtitles\b", filter_text):
        raise RuntimeError("This FFmpeg build does not include the libass subtitles filter. Install an FFmpeg build with libass support.")
    return ffmpeg


def _run(command: list[str], *, cwd: Path | None = None) -> None:
    result = subprocess.run(command, cwd=str(cwd) if cwd else None, capture_output=True, text=True, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "FFmpeg failed without diagnostic output")[-5000:]
        raise RuntimeError(f"FFmpeg failed: {detail}")


def _motion_strength(video_zoom: float, total_frames: int) -> float:
    """Turn the slider strength into modest zoom suitable for a still image.

    The previous full 12-15% diagonal move over a single short beat was too fast,
    and cosine easing looked like a freeze at the start/end. Reduce intensity for
    short clips, but keep 4-6% settings visibly moving at a constant rate.
    """
    zoom = max(0.0, min(0.15, float(video_zoom)))
    duration = max(0.0, (total_frames - 1) / FPS)
    duration_factor = 0.40 + 0.60 * min(1.0, duration / 8.0)
    return min(zoom * duration_factor, 0.02 + duration * 0.012)


def _render_clip(
    image: Path,
    output: Path,
    body_frames: int,
    tail_frames: int,
    settings: dict[str, Any],
    seed: str,
    portrait_scroll: bool = False,
) -> None:
    """Render a continuous centered push with genuine subpixel sampling.

    FFmpeg's zoompan filter rounds crop offsets to integer pixels, so slow
    movement can freeze for multiple frames and then jump by several pixels.
    Perspective with a symmetric source rectangle and per-frame cubic sampling
    avoids these discrete jumps without pulling in extra Python dependencies.
    Motion continues through the dissolve tail to avoid a freeze at cuts.
    """
    ffmpeg = get_ffmpeg_executable()
    if not ffmpeg:
        raise RuntimeError("FFmpeg is not installed. Open Local tools and install FFmpeg.")
    with __import__("PIL.Image", fromlist=["Image"]).open(image) as source:
        width, height = source.size
    total_frames = body_frames + tail_frames
    motion = _motion_strength(float(settings.get("video_zoom", 0.05)), total_frames)
    framing = str(settings.get("framing", "fit"))
    is_tall = height / max(1, width) >= 1.25

    if portrait_scroll and is_tall:
        # A comic page deliberately travels from top to bottom. Avoid the old
        # cosine speed-up / freeze which looked like shaking at scene changes.
        elapsed = f"min(n/{max(1, total_frames - 1)},1)"
        filter_graph = (
            f"scale=1920:-2,crop=1920:1080:0:'(ih-1080)*{elapsed}',"
            "fps=30,format=yuv420p"
        )
        command = [ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(image),
                   "-vf", filter_graph, "-frames:v", str(total_frames), "-an", "-c:v", "libx264",
                   "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(output)]
    else:
        if framing == "fill":
            base = "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080"
        else:
            base = (
                "split[bg][fg];[bg]scale=96:54,boxblur=4:1,scale=1920:1080,eq=brightness=-0.10[back];"
                "[fg]scale=1920:1080:force_original_aspect_ratio=decrease[front];"
                "[back][front]overlay=(W-w)/2:(H-h)/2"
            )
        if motion > 0:
            # The symmetric inset maps destination corners to fractional
            # source coordinates. For a desired zoom (1+m), the source width
            # is 1/(1+m) of the original width. Interpolation is cubic and
            # evaluated every frame; no integer crop position can jump.
            # `on` is zero-indexed output frame count for the perspective
            # filter; the input is fed at exactly FPS, one frame per output.
            progress = f"on/{max(1, total_frames - 1)}"
            inset = f"(1-1/(1+{motion:.6f}*{progress}))/2"
            zoom_filter = (
                ",format=yuv444p"
                ",perspective="
                f"x0='W*({inset})':y0='H*({inset})':"
                f"x1='W*(1-({inset}))':y1='H*({inset})':"
                f"x2='W*({inset})':y2='H*(1-({inset}))':"
                f"x3='W*(1-({inset}))':y3='H*(1-({inset}))':"
                "sense=source:eval=frame:interpolation=cubic"
            )
        else:
            zoom_filter = ",fps=30"
        filter_graph = f"[0:v]{base}{zoom_filter},format=yuv420p[v]"
        command = [ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(image),
                   "-filter_complex", filter_graph, "-map", "[v]", "-frames:v", str(total_frames),
                   "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(output)]

    output.parent.mkdir(parents=True, exist_ok=True)
    _run(command)
    if not output.is_file() or output.stat().st_size < 1000:
        raise RuntimeError(f"FFmpeg did not produce a valid clip for {image.name}")


def _join_group(inputs: list[Path], body_durations: list[float], output: Path, final_has_tail: bool) -> Path:
    if len(inputs) == 1:
        shutil.copy2(inputs[0], output)
        return output
    ffmpeg = get_ffmpeg_executable()
    if not ffmpeg:
        raise RuntimeError("FFmpeg is not installed. Open Settings and install the local production tools.")
    command = [ffmpeg, "-y", "-loglevel", "error"]
    for path in inputs:
        command.extend(["-i", str(path)])
    graph: list[str] = []
    previous = "0:v"
    elapsed = 0.0
    for index in range(1, len(inputs)):
        output_label = f"v{index}"
        elapsed += body_durations[index - 1]
        graph.append(
            f"[{previous}][{index}:v]xfade=transition=fade:duration={CROSSFADE_SECONDS}:offset={elapsed:.6f}[{output_label}]"
        )
        previous = output_label
    command.extend([
        "-filter_complex", ";".join(graph), "-map", f"[{previous}]", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output),
    ])
    _run(command)
    return output


def _join_clips(clips: list[Path], durations: list[float], work_dir: Path) -> Path:
    if not clips:
        raise RuntimeError("No image clips were rendered")
    current_paths = clips
    current_durations = durations
    level = 0
    while len(current_paths) > 1:
        next_paths: list[Path] = []
        next_durations: list[float] = []
        for start in range(0, len(current_paths), JOIN_GROUP_SIZE):
            group_paths = current_paths[start:start + JOIN_GROUP_SIZE]
            group_durations = current_durations[start:start + JOIN_GROUP_SIZE]
            has_next_group = start + JOIN_GROUP_SIZE < len(current_paths)
            group_out = work_dir / f"join_l{level}_{start // JOIN_GROUP_SIZE:04d}.mp4"
            _join_group(group_paths, group_durations, group_out, has_next_group)
            next_paths.append(group_out)
            next_durations.append(sum(group_durations))
        current_paths = next_paths
        current_durations = next_durations
        level += 1
    return current_paths[0]


def _write_narration_track(timeline: list[dict[str, Any]], output: Path) -> None:
    with wave.open(str(output), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(24_000)
        silence_cache: bytes | None = None
        for unit in timeline:
            for segment in unit["segments"]:
                audio_path = segment["audio_path"]
                if audio_path is None:
                    frames = max(1, round(float(segment["duration"]) * 24_000))
                    if silence_cache is None or len(silence_cache) != frames * 2:
                        silence_cache = b"\x00\x00" * frames
                    target.writeframesraw(silence_cache)
                    continue
                with wave.open(str(audio_path), "rb") as source:
                    if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, 24_000):
                        raise RuntimeError(f"Narration format mismatch in {audio_path.name}. Regenerate narration before rendering.")
                    target.writeframesraw(source.readframes(source.getnframes()))


def assemble_project_video(project_id: str, context: JobContext, force: bool = False) -> Path:
    project = get_project(project_id)
    project_dir = Path(str(project["project_path"])).resolve()
    settings = _settings(project_dir / "project.sqlite")
    timeline = _read_timeline(project, settings)
    ffmpeg = _verify_ffmpeg(bool(settings.get("burn_subtitles", True)))
    video_dir = project_dir / "video"
    clip_dir = video_dir / "_clips"
    export_dir = video_dir / "exports"
    clip_dir.mkdir(parents=True, exist_ok=True)
    export_dir.mkdir(parents=True, exist_ok=True)

    context.report(0.0, "Preparing video timeline")
    clips: list[Path] = []
    durations: list[float] = []
    total_duration = sum(float(item["duration"]) for item in timeline)
    elapsed_seconds = 0.0
    previous_frame = 0
    for index, item in enumerate(timeline):
        context.check_pause()
        duration = float(item["duration"])
        next_frame = max(previous_frame + 1, round((elapsed_seconds + duration) * FPS))
        body_frames = next_frame - previous_frame
        previous_frame = next_frame
        elapsed_seconds += duration
        tail_frames = CROSSFADE_FRAMES if index < len(timeline) - 1 else 0
        image = item["image_path"]
        stat = image.stat()
        signature_source = "|".join([
            CACHE_VERSION, str(image), str(stat.st_mtime_ns), str(stat.st_size),
            str(body_frames), str(tail_frames), str(settings.get("video_zoom", 0.05)),
            str(settings.get("framing", "fit")), str(settings.get("page_orient", "portrait")),
            str(len(item["rows"])),
            str(item["unit_id"]),
        ])
        signature = hashlib.sha1(signature_source.encode("utf-8")).hexdigest()[:12]
        clip = clip_dir / f"u{index+1:05d}_{signature}.mp4"
        if force or not clip.is_file() or clip.stat().st_size < 1000:
            _render_clip(
                image, clip, body_frames, tail_frames, settings, item["unit_id"],
                portrait_scroll=len(item["rows"]) > 1 and settings.get("page_orient") == "portrait",
            )
        clips.append(clip)
        durations.append(body_frames / FPS)
        context.report(0.05 + 0.65 * ((index + 1) / len(timeline)), f"Rendered image unit {index + 1}/{len(timeline)}")

    context.check_pause()
    context.report(0.71, "Joining scene clips — this can take several minutes")
    joined = _join_clips(clips, durations, clip_dir)
    context.report(0.74, "Preparing narration and subtitles")

    narration = video_dir / "narration_track.wav"
    _write_narration_track(timeline, narration)
    captions = video_dir / "captions.ass"
    captions.write_text(build_ass(timeline, int(settings.get("subtitle_size", 42))), encoding="utf-8-sig")

    output = export_dir / "output.mp4"
    temporary = export_dir / "output.rendering.mp4"
    filters: list[str] = []
    if bool(settings.get("burn_subtitles", True)):
        escaped = str(captions.resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
        filters.append(f"subtitles=filename='{escaped}'")
    filters.append("fade=t=in:st=0:d=0.6")
    filters.append(f"fade=t=out:st={max(0.0, total_duration - 0.8):.3f}:d=0.8")
    audio_filters = ["afade=t=in:st=0:d=0.3", f"afade=t=out:st={max(0.0, total_duration - 0.8):.3f}:d=0.8"]
    command = [
        ffmpeg, "-y", "-loglevel", "error", "-i", str(joined), "-i", str(narration),
        "-vf", ",".join(filters), "-af", ",".join(audio_filters),
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(temporary),
    ]
    context.check_pause()
    context.report(0.80, "Final encoding and subtitle rendering — this can take several minutes")
    _run(command)
    if not temporary.is_file() or temporary.stat().st_size < 1000:
        raise RuntimeError("Final video export was not created")
    temporary.replace(output)
    context.report(1.0, "Video export complete")
    return output


def get_video_path(project_id: str) -> Path:
    project = get_project(project_id)
    project_dir = Path(str(project["project_path"])).resolve()
    path = project_dir / "video" / "exports" / "output.mp4"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No video export exists yet")
    return path


def get_video_info(project_id: str) -> dict[str, Any]:
    project = get_project(project_id)
    project_dir = Path(str(project["project_path"])).resolve()
    path = project_dir / "video" / "exports" / "output.mp4"
    if not path.is_file():
        return {"available": False, "path": None, "size_bytes": 0}
    return {
        "available": True,
        "path": "video/exports/output.mp4",
        "size_bytes": path.stat().st_size,
        "updated_at": path.stat().st_mtime,
        "url": f"/api/projects/{project_id}/video/preview",
    }
