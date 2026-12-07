"""Speech to word-level timestamps with local whisper.cpp."""
import json
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from . import config

NON_WORD = re.compile(r"^[\[\(♪*].*[\]\)♪*]?$")

# Phrases whisper invents over music or silence (subtitle credits from its
# training data). A segment containing one of these is dropped whole.
HALLUCINATIONS = re.compile(
    r"редактор субтитров|корректор|субтитры (сделал|создавал|подогнал)|"
    r"продолжение следует|спасибо за просмотр|подписывайтесь на канал|"
    r"dimatorzok|amara\.org|thanks for watching|subtitles by",
    re.IGNORECASE,
)


def run(cmd: List[str], cwd: Optional[Path] = None, allow_fail: bool = False) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if result.returncode != 0 and not allow_fail:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{result.stderr[-2000:]}")
    return result


def extract_wav(src: Path, wav: Path) -> Path:
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ar", "16000", "-ac", "1", str(wav)])
    return wav


def run_whisper(wav: Path, out_base: Path, lang: str) -> Path:
    if not config.WHISPER_MODEL.exists():
        raise FileNotFoundError(f"Whisper model not found: {config.WHISPER_MODEL}")
    run([
        config.WHISPER_BIN, "-m", str(config.WHISPER_MODEL), "-l", lang,
        "-oj", "-of", str(out_base), "-f", str(wav),
    ])
    return out_base.with_suffix(".json")


def parse_whisper_json(data: Dict) -> List[Dict]:
    """Whisper.cpp phrase segments as [{text, start, end}] in seconds.

    Phrase boundaries from whisper are reliable; its per-word stamps are not
    (they bunch up inside pauses), so words are timed later from the phrase.
    """
    segments: List[Dict] = []
    for seg in data.get("transcription", []):
        raw = seg.get("text", "")
        if HALLUCINATIONS.search(raw):
            continue
        text = " ".join(t for t in raw.split() if not NON_WORD.match(t))
        if not text:
            continue
        segments.append({
            "text": text,
            "start": seg["offsets"]["from"] / 1000.0,
            "end": seg["offsets"]["to"] / 1000.0,
        })
    return segments


THOUSANDS_GROUP = re.compile(r"^\d{3}([.,!?…;:]*)$")
LEADING_DIGITS = re.compile(r"^\d{1,3}(\d{3})*$")


def join_number_groups(tokens: List[str]) -> List[str]:
    """Whisper writes 4990 as "4 990": glue digit groups back into one number."""
    out: List[str] = []
    for tok in tokens:
        if out and LEADING_DIGITS.match(out[-1]) and THOUSANDS_GROUP.match(tok):
            out[-1] = out[-1] + tok
        else:
            out.append(tok)
    return out


def split_into_words(segments: List[Dict]) -> List[Dict]:
    """Spread each phrase's time over its words by character count."""
    words: List[Dict] = []
    for seg in segments:
        tokens = join_number_groups(seg["text"].split())
        weights = [len(t) + 1 for t in tokens]
        total = sum(weights)
        span = max(0.0, seg["end"] - seg["start"])
        t = seg["start"]
        for tok, wgt in zip(tokens, weights):
            d = span * wgt / total
            words.append({"text": tok, "start": round(t, 3), "end": round(t + d, 3)})
            t += d
    return words


def transcribe(src: Path, work: Path, lang: str) -> List[Dict]:
    """Phrase segments (source timeline) for the video's speech."""
    wav = extract_wav(src, work / "audio.wav")
    json_path = run_whisper(wav, work / "whisper", lang)
    segments = parse_whisper_json(json.loads(json_path.read_text(encoding="utf-8")))
    if not segments:
        raise RuntimeError("В видео не найдено речи (только музыка или тишина): монтажёру нечего резать и подписывать.")
    return segments
