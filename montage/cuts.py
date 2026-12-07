"""Pause detection, jump-cut rendering and time remapping."""
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple

from . import config
from .transcribe import run

Segment = Tuple[float, float]

SILENCE_START = re.compile(r"silence_start: (-?[\d.]+)")
SILENCE_END = re.compile(r"silence_end: ([\d.]+)")


def probe_duration(src: Path) -> float:
    out = run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", str(src),
    ]).stdout.strip()
    return float(out)


def parse_silences(stderr: str, duration: float) -> List[Segment]:
    starts = [max(0.0, float(x)) for x in SILENCE_START.findall(stderr)]
    ends = [float(x) for x in SILENCE_END.findall(stderr)]
    if len(ends) < len(starts):  # silence runs to the end of the file
        ends.append(duration)
    return list(zip(starts, ends))


def detect_silences(src: Path, duration: float) -> List[Segment]:
    result = subprocess.run(
        [
            "ffmpeg", "-v", "info", "-i", str(src), "-af",
            f"silencedetect=noise={config.SILENCE_NOISE_DB}dB:d={config.SILENCE_MIN_DUR}",
            "-f", "null", "-",
        ],
        capture_output=True, text=True,
    )
    return parse_silences(result.stderr, duration)


def keep_segments(
    duration: float,
    silences: List[Segment],
    pad: float = config.SPEECH_PAD,
    min_keep: float = config.MIN_SEGMENT,
) -> List[Segment]:
    """Speech segments = the complement of silences, padded and merged."""
    speech: List[Segment] = []
    cursor = 0.0
    for s, e in sorted(silences):
        if s > cursor:
            speech.append((cursor, s))
        cursor = max(cursor, e)
    if cursor < duration:
        speech.append((cursor, duration))

    padded = [(max(0.0, s - pad), min(duration, e + pad)) for s, e in speech]
    merged: List[Segment] = []
    for s, e in padded:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    kept = [(round(s, 3), round(e, 3)) for s, e in merged if e - s >= min_keep]
    return kept or [(0.0, duration)]


def remap_time(t: float, segments: List[Segment]) -> float:
    """Map a source time to the cut timeline; times inside a cut snap forward."""
    offset = 0.0
    for s, e in segments:
        if t < s:
            return offset
        if t <= e:
            return offset + (t - s)
        offset += e - s
    return offset


def remap_segments(segments_text: List[Dict], keep: List[Segment]) -> List[Dict]:
    """Move phrase segments onto the cut timeline (removed pauses shrink them)."""
    out = []
    for seg in segments_text:
        start = remap_time(seg["start"], keep)
        end = max(remap_time(seg["end"], keep), start + 0.1)
        out.append({**seg, "start": round(start, 3), "end": round(end, 3)})
    return out


def build_cut_filter(segments: List[Segment]) -> str:
    vf = (
        f"scale={config.WIDTH}:{config.HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={config.WIDTH}:{config.HEIGHT},fps={config.FPS},setsar=1"
    )
    parts = []
    labels = []
    fade = 0.012
    for i, (s, e) in enumerate(segments):
        d = e - s
        parts.append(f"[0:v]trim={s}:{e},setpts=PTS-STARTPTS,{vf}[v{i}]")
        parts.append(
            f"[0:a]atrim={s}:{e},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d={fade},afade=t=out:st={max(0.0, d - fade):.3f}:d={fade}[a{i}]"
        )
        labels.append(f"[v{i}][a{i}]")
    parts.append(f"{''.join(labels)}concat=n={len(segments)}:v=1:a=1[v][a]")
    return ";".join(parts)


def cut_video(src: Path, segments: List[Segment], out: Path) -> Path:
    filter_path = out.with_suffix(".filter.txt")
    filter_path.write_text(build_cut_filter(segments), encoding="utf-8")
    run([
        "ffmpeg", "-y", "-v", "error", "-i", str(src),
        "-/filter_complex", str(filter_path),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-g", str(config.FPS), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(out),
    ])
    return out
