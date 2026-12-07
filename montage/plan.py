"""Turn timed words into an editable edit plan (edit.json).

The plan is plain data so Claude Code (or a person) can tweak it — change a
group's kind, the accent word, the colours — and rebuild without re-transcribing.
"""
import re
from typing import Dict, List, Optional, Tuple

from . import config

SENTENCE_END = re.compile(r"[.!?…,;:]$")
TRAILING_PUNCT = re.compile(r"[.!?…,;:]+$")
DIGITS = re.compile(r"^\d[\d\s.,]*$")
LETTERS = re.compile(r"[^\wА-Яа-яЁё]")


def clean(text: str) -> str:
    return TRAILING_PUNCT.sub("", text)


def letter_count(text: str) -> int:
    return len(LETTERS.sub("", text))


def is_number(text: str) -> bool:
    return bool(DIGITS.match(clean(text)))


def is_price(text: str, unit: Optional[str]) -> bool:
    """A number becomes a price card when it has a currency or 3+ digits."""
    return is_number(text) and (unit is not None or len(re.sub(r"\D", "", text)) >= 3)


def format_number(text: str) -> str:
    digits = re.sub(r"\D", "", text)
    if len(digits) < 4:
        return digits
    groups = []
    while digits:
        groups.insert(0, digits[-3:])
        digits = digits[:-3]
    return " ".join(groups)  # thin space, like "4 980"


def currency_for(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    return config.CURRENCY_UNITS.get(clean(text).lower())


def group_words(words: List[Dict]) -> List[List[Dict]]:
    groups: List[List[Dict]] = []
    current: List[Dict] = []
    for i, w in enumerate(words):
        current.append(w)
        chars = sum(len(x["text"]) + 1 for x in current)
        nxt = words[i + 1] if i + 1 < len(words) else None
        pause = (nxt["start"] - w["end"]) if nxt else 1.0
        # Keep "4980 тенге" together so the price reads as one unit.
        if nxt and is_number(w["text"]) and currency_for(nxt["text"]):
            continue
        if (
            SENTENCE_END.search(w["text"])
            or pause >= config.GROUP_PAUSE_BREAK
            or len(current) >= config.GROUP_MAX_WORDS
            or chars >= config.GROUP_MAX_CHARS
        ):
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def pick_accent(group: List[Dict]) -> Optional[int]:
    """Index of the word to emphasise: the longest, later words win ties."""
    best, best_len = None, 3
    for i, w in enumerate(group):
        n = letter_count(w["text"])
        if n >= best_len:
            best, best_len = i, n
    return best


def word_entry(w: Dict) -> Dict:
    return {"text": w["text"], "start": w["start"]}


def make_group(gid: str, group: List[Dict], start: float, end: float, kind_cycle: int) -> Dict:
    base = {"id": gid, "start": round(start, 3), "end": round(end, 3)}
    for i, w in enumerate(group):
        unit = currency_for(group[i + 1]["text"]) if i + 1 < len(group) else None
        if is_price(w["text"], unit):
            return {
                **base,
                "kind": "price",
                "line1": [word_entry(x) for x in group[:i]],
                "accent": {
                    "text": format_number(w["text"]) + (f" {unit}" if unit else ""),
                    "start": w["start"],
                },
                "tail": [] if unit else [word_entry(x) for x in group[i + 1:]],
            }
    idx = pick_accent(group)
    if idx is None:
        return {**base, "kind": "plain", "line1": [word_entry(x) for x in group], "accent": None, "tail": []}
    return {
        **base,
        "kind": "script" if kind_cycle % 2 == 0 else "bold",
        "line1": [word_entry(x) for x in group[:idx]],
        "accent": word_entry(group[idx]),
        "tail": [word_entry(x) for x in group[idx + 1:]],
    }


def group_windows(raw_groups: List[List[Dict]], duration: float) -> List[Tuple[float, float]]:
    """Back-to-back, never-overlapping [start, end) windows, one per group."""
    starts: List[float] = []
    for n, g in enumerate(raw_groups):
        floor = config.FIRST_CAPTION_MIN_START if n == 0 else starts[-1] + config.GROUP_MIN_SHOW
        starts.append(min(max(floor, g[0]["start"] - 0.05), duration))
    windows = []
    for n, g in enumerate(raw_groups):
        next_start = starts[n + 1] if n + 1 < len(starts) else duration
        wanted = max(g[-1]["end"] + config.GROUP_TAIL, starts[n] + config.GROUP_MIN_SHOW)
        windows.append((round(starts[n], 3), round(min(wanted, next_start), 3)))
    return windows


def build_plan(words: List[Dict], duration: float, source: str) -> Dict:
    raw_groups = group_words(words)
    windows = group_windows(raw_groups, duration)
    groups = []
    accents = 0
    for n, (g, (start, end)) in enumerate(zip(raw_groups, windows)):
        entry = make_group(f"g{n}", g, start, end, accents)
        if entry["kind"] in ("script", "bold"):
            accents += 1
        groups.append(entry)
    return {
        "version": 1,
        "source": source,
        "duration": round(duration, 3),
        "width": config.WIDTH,
        "height": config.HEIGHT,
        "style": dict(config.DEFAULT_STYLE),
        "music": None,
        "groups": groups,
    }
