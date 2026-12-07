"""Shared constants and paths for the montage pipeline."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = ROOT / "template"
JOBS_DIR = ROOT / "jobs"

WHISPER_BIN = os.environ.get("MONTAGE_WHISPER_BIN", "whisper-cli")
WHISPER_MODEL = Path(
    os.environ.get(
        "MONTAGE_WHISPER_MODEL",
        str(Path.home() / ".cache/whisper.cpp/ggml-large-v3-turbo.bin"),
    )
)
HYPERFRAMES_CLI = Path(
    os.environ.get(
        "MONTAGE_HYPERFRAMES_CLI",
        str(
            Path.home()
            / ".claude/plugins/cache/hyperframes/hyperframes/0.10.15/skills/hyperframes/scripts/plugin-cli.mjs"
        ),
    )
)
SFX_DIR = Path(
    os.environ.get(
        "MONTAGE_SFX_DIR",
        str(
            Path.home()
            / ".claude/plugins/cache/hyperframes/hyperframes/0.10.15/skills/media-use/audio/assets/sfx"
        ),
    )
)

# Output frame (vertical Reels / Shorts / TikTok).
WIDTH = 1080
HEIGHT = 1920
FPS = 30

# Pause removal.
SILENCE_NOISE_DB = -35
SILENCE_MIN_DUR = 0.35  # seconds of quiet before it counts as a pause
SPEECH_PAD = 0.08  # seconds of breath kept around each speech segment
MIN_SEGMENT = 0.25  # drop kept segments shorter than this

# Caption grouping.
GROUP_MAX_WORDS = 4
GROUP_MAX_CHARS = 30
GROUP_PAUSE_BREAK = 0.15
FIRST_CAPTION_MIN_START = 0.1
GROUP_TAIL = 0.35  # how long a group lingers after its last word
GROUP_MIN_SHOW = 0.3  # shortest time a caption group stays readable

DEFAULT_STYLE = {
    "bg": "#F4F3F1",
    "ink": "#1C1C1E",
    "accent": "#D81E2A",
    "caption_top": 430,
    "price_top": 380,  # price cards sit above the shrunken video card
    "halo": "rgba(255, 255, 255, 0.85)",  # glow that keeps text readable on busy footage
    "music_volume": 0.12,
}

CURRENCY_UNITS = {
    "тенге": "₸",
    "тг": "₸",
    "рублей": "₽",
    "рубля": "₽",
    "рубль": "₽",
    "долларов": "$",
    "доллара": "$",
    "доллар": "$",
    "евро": "€",
}
