"""Write a HyperFrames project (index.html + captions scene) from an edit plan."""
import json
import shutil
from html import escape
from pathlib import Path
from typing import Dict, List, Tuple

from . import config
from .cuts import probe_duration
from .transcribe import run

# Average glyph width as a fraction of font size, per face (Cyrillic-heavy text).
GLYPH_WIDTH = {"inter": 0.52, "script": 0.46, "bold": 0.72}
MAX_TEXT_WIDTH = 740  # inside the 120–888 px band every platform leaves clear

CARD_SCALE = 0.56
CARD_SHIFT_Y = 300
PUNCH_SCALE = 1.08

SFX_FOR_KIND: Dict[str, List[Tuple[str, str, float, float]]] = {
    # kind: [(file, anchor, offset, volume)] — anchor is "group" or "accent"
    "price": [("whoosh-short.mp3", "group", -0.05, 0.45), ("pop.mp3", "accent", 0.0, 0.5)],
    "bold": [("click-soft.mp3", "accent", 0.0, 0.55)],
}


def fit_size(text: str, base: int, face: str, max_width: int = MAX_TEXT_WIDTH) -> int:
    n = max(1, len(text))
    return int(min(base, max_width / (GLYPH_WIDTH[face] * n)))


def r(x: float) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".") or "0"


# ---------- captions scene ----------

def word_spans(gid: str, part: str, words: List[Dict]) -> str:
    return " ".join(
        f'<span class="w" id="{gid}-{part}{i}">{escape(w["text"])}</span>' for i, w in enumerate(words)
    )


def group_html(g: Dict) -> str:
    gid, kind = g["id"], g["kind"]
    dur = g["end"] - g["start"]
    line1_text = " ".join(w["text"] for w in g["line1"])
    tail_text = " ".join(w["text"] for w in g["tail"])
    inner = []
    if g["line1"]:
        face = "script" if kind == "price" else "inter"
        size = fit_size(line1_text, 96 if kind == "price" else 54, face)
        cls = "l1 l1-script" if kind == "price" else "l1"
        inner.append(f'<div class="{cls}" style="font-size:{size}px">{word_spans(gid, "a", g["line1"])}</div>')
    acc = g.get("accent")
    if acc:
        text = acc["text"].rstrip(".,!?…;:") if kind == "bold" else acc["text"]
        face = {"script": "script", "bold": "bold", "price": "bold"}.get(kind, "inter")
        base = {"script": 132, "bold": 128, "price": 190}.get(kind, 54)
        size = fit_size(text + " " * (len(tail_text) // 3), base, face)
        dot = f'<span class="dot" id="{gid}-dot">.</span>' if kind == "bold" else ""
        tail = f' <span class="tail">{word_spans(gid, "t", g["tail"])}</span>' if g["tail"] else ""
        inner.append(
            f'<div class="acc acc-{kind}" style="font-size:{size}px">'
            f'<span class="aw" id="{gid}-acc">{escape(text)}{dot}</span>{tail}</div>'
        )
    elif g["tail"]:
        inner.append(f'<div class="l1">{word_spans(gid, "t", g["tail"])}</div>')
    return (
        f'<div id="{gid}" class="clip grp{" grp-price" if kind == "price" else ""}" data-start="{r(g["start"])}" data-duration="{r(dur)}" '
        f'data-track-index="0" data-layout-allow-overlap>\n'
        f'  <div class="cap" id="{gid}-cap">{"".join(inner)}</div>\n</div>'
    )


def group_tweens(g: Dict) -> List[str]:
    gid, kind = g["id"], g["kind"]
    t = []
    t.append(f'tl.fromTo("#{gid}-cap",{{opacity:0}},{{opacity:1,duration:0.08}},{r(g["start"])});')
    for part, words in (("a", g["line1"]), ("t", g["tail"])):
        for i, w in enumerate(words):
            t.append(
                f'tl.fromTo("#{gid}-{part}{i}",{{opacity:0,y:14,filter:"blur(6px)"}},'
                f'{{opacity:1,y:0,filter:"blur(0px)",duration:0.22,ease:"power3.out"}},{r(max(g["start"], w["start"] - 0.04))});'
            )
    acc = g.get("accent")
    if acc:
        at = r(max(g["start"], acc["start"] - 0.04))
        if kind == "script":
            t.append(
                f'tl.fromTo("#{gid}-acc",{{opacity:0,scale:0.86,rotation:-9,filter:"blur(8px)"}},'
                f'{{opacity:1,scale:1,rotation:-4,filter:"blur(0px)",duration:0.38,ease:"back.out(2)"}},{at});'
            )
        else:
            t.append(
                f'tl.fromTo("#{gid}-acc",{{opacity:0,scale:1.28,filter:"blur(12px)"}},'
                f'{{opacity:1,scale:1,filter:"blur(0px)",duration:0.26,ease:"power4.out"}},{at});'
            )
        if kind == "bold":
            t.append(
                f'tl.fromTo("#{gid}-dot",{{scale:0}},{{scale:1,duration:0.25,ease:"back.out(3)"}},{r(float(at) + 0.14)});'
            )
    end = g["end"]
    t.append(f'tl.fromTo("#{gid}-cap",{{opacity:1}},{{opacity:0,duration:0.12,ease:"power2.in",immediateRender:false}},{r(end - 0.12)});')
    return t


def captions_html(plan: Dict) -> str:
    s = plan["style"]
    halo = s.get("halo", "rgba(255, 255, 255, 0.85)")
    groups = "\n".join(group_html(g) for g in plan["groups"])
    tweens = "\n    ".join(tw for g in plan["groups"] for tw in group_tweens(g))
    return f"""<template>
  <style>
    @font-face {{ font-family: "Marck Script"; src: url("assets/fonts/MarckScript-Regular.ttf"); }}
    #root {{ position: absolute; inset: 0; }}
    .grp {{ position: absolute; left: 120px; top: {s["caption_top"]}px; width: 768px; }}
    .grp-price {{ top: {s.get("price_top", 380)}px; }}
    .cap {{
      width: 100%; text-align: center; color: {s["ink"]}; overflow: visible;
      text-shadow: 0 0 24px {halo}, 0 0 6px {halo};
    }}
    .l1 {{ font-family: "Inter"; font-weight: 500; letter-spacing: -0.02em; line-height: 1.15; }}
    .l1-script {{ font-family: "Marck Script"; color: {s["accent"]}; letter-spacing: 0; transform: rotate(-3deg); }}
    .w {{ display: inline-block; }}
    .acc {{ line-height: 1.0; margin-top: 4px; white-space: nowrap; }}
    .aw {{ display: inline-block; transform-origin: 50% 60%; }}
    .acc-script .aw {{ font-family: "Marck Script"; color: {s["accent"]}; }}
    .acc-bold .aw, .acc-price .aw {{ font-family: "Montserrat"; font-weight: 900; letter-spacing: -0.045em; }}
    .acc-plain .aw {{ font-family: "Inter"; font-weight: 400; }}
    .dot {{ display: inline-block; color: {s["accent"]}; }}
    .tail {{ font-family: "Inter"; font-weight: 500; font-size: 52px; letter-spacing: -0.02em; vertical-align: middle; color: {s["ink"]}; }}
  </style>
  <div id="root" data-composition-id="captions" data-width="{plan["width"]}" data-height="{plan["height"]}">
{groups}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    {tweens}
    window.__timelines["captions"] = tl;
  </script>
</template>
"""


# ---------- root composition ----------

def frame_tweens(plan: Dict) -> List[str]:
    """Card mode for prices, punch-ins for bold accents — all on the #frame wrapper."""
    t = []
    rest = "{scale:1,y:0,borderRadius:0}"
    card = f"{{scale:{CARD_SCALE},y:{CARD_SHIFT_Y},borderRadius:56}}"
    for g in plan["groups"]:
        s, e = g["start"], g["end"]
        lazy = ",immediateRender:false" if t else ""
        if g["kind"] == "price":
            t.append(f'tl.fromTo("#frame",{rest},{{...{card},duration:0.5,ease:"expo.out"{lazy}}},{r(s)});')
            t.append(f'tl.fromTo("#frame",{card},{{...{rest},duration:0.4,ease:"power3.inOut",immediateRender:false}},{r(max(s + 0.5, e - 0.4))});')
        elif g["kind"] == "bold" and g.get("accent"):
            a = g["accent"]["start"]
            t.append(f'tl.fromTo("#frame",{rest},{{scale:{PUNCH_SCALE},y:0,borderRadius:0,duration:0.22,ease:"power3.out"{lazy}}},{r(a)});')
            t.append(f'tl.fromTo("#frame",{{scale:{PUNCH_SCALE},y:0,borderRadius:0}},{{...{rest},duration:0.3,ease:"power2.inOut",immediateRender:false}},{r(max(a + 0.22, e - 0.3))});')
    return t


def plan_sfx(plan: Dict, sfx_lengths: Dict[str, float]) -> List[Dict]:
    cues = []
    for g in plan["groups"]:
        for name, anchor, offset, vol in SFX_FOR_KIND.get(g["kind"], []):
            if anchor == "accent" and not g.get("accent"):
                continue
            base = g["start"] if anchor == "group" else g["accent"]["start"]
            start = max(0.0, base + offset)
            dur = min(sfx_lengths.get(name, 1.0), plan["duration"] - start)
            if dur > 0.05:
                cues.append({"file": name, "start": start, "duration": dur, "volume": vol})
    lanes_end: List[float] = []
    for c in sorted(cues, key=lambda c: c["start"]):
        lane = next((i for i, end in enumerate(lanes_end) if end <= c["start"]), None)
        if lane is None:
            lanes_end.append(0.0)
            lane = len(lanes_end) - 1
        lanes_end[lane] = c["start"] + c["duration"]
        c["lane"] = 3 + lane
    return cues


def index_html(plan: Dict, sfx: List[Dict], music: str) -> str:
    s = plan["style"]
    d = plan["duration"]
    w, h = plan["width"], plan["height"]
    audio = []
    for i, c in enumerate(sfx):
        audio.append(
            f'<audio id="sfx{i}" class="clip" data-start="{r(c["start"])}" data-duration="{r(c["duration"])}" '
            f'data-track-index="{c["lane"]}" data-volume="{c["volume"]}" src="assets/sfx/{c["file"]}"></audio>'
        )
    if music:
        audio.append(
            f'<audio id="music" class="clip" data-start="0" data-duration="{r(d)}" data-track-index="9" '
            f'data-volume="{s["music_volume"]}" data-fade-out="1.2" src="{music}"></audio>'
        )
    audio_html = "\n      ".join(audio)
    tweens = "\n      ".join(frame_tweens(plan))
    return f"""<!doctype html>
<html lang="ru">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={w}, height={h}" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: {w}px; height: {h}px; overflow: hidden; background: {s["bg"]}; }}
      #root {{ position: relative; width: 100%; height: 100%; }}
      #bg {{
        position: absolute; inset: 0;
        background:
          radial-gradient(circle at 100% 100%, {s["accent"]}55 0%, transparent 34%),
          radial-gradient(circle at 0% 0%, {s["accent"]}2e 0%, transparent 30%),
          {s["bg"]};
      }}
      #frame {{
        position: absolute; inset: 0; overflow: hidden; transform-origin: 50% 50%;
        box-shadow: 0 40px 90px rgba(0, 0, 0, 0.22);
      }}
      #footage {{ position: absolute; left: 0; top: 0; width: {w}px; height: {h}px; object-fit: cover; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{r(d)}" data-width="{w}" data-height="{h}" data-fps="{config.FPS}">
      <div id="bg"></div>
      <div id="frame" data-layout-allow-overflow>
        <video id="footage" class="clip" data-start="0" data-duration="{r(d)}" data-track-index="0" data-has-audio="true" playsinline src="assets/{plan["source"]}"></video>
      </div>
      <div id="captions" data-composition-id="captions" data-composition-src="compositions/captions.html"
        data-start="0" data-duration="{r(d)}" data-track-index="1" data-track-kind="captions"
        data-width="{w}" data-height="{h}" style="z-index: 5"></div>
      {audio_html}
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      {tweens}
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""


def write_project(plan: Dict, job: Path) -> Path:
    project = job / "project"
    assets = project / "assets"
    (assets / "fonts").mkdir(parents=True, exist_ok=True)
    (assets / "sfx").mkdir(parents=True, exist_ok=True)
    (project / "compositions").mkdir(parents=True, exist_ok=True)

    for name in ("hyperframes.json", "package.json"):
        shutil.copy2(config.TEMPLATE_DIR / name, project / name)
    for font in (config.TEMPLATE_DIR / "fonts").iterdir():
        shutil.copy2(font, assets / "fonts" / font.name)
    src_video = job / "work" / plan["source"]
    dst_video = assets / plan["source"]
    if not dst_video.exists() or dst_video.stat().st_mtime < src_video.stat().st_mtime:
        shutil.copy2(src_video, dst_video)

    names = {name for cues in SFX_FOR_KIND.values() for name, *_ in cues}
    lengths = {}
    for name in names:
        shutil.copy2(config.SFX_DIR / name, assets / "sfx" / name)
        lengths[name] = probe_duration(assets / "sfx" / name)

    music = ""
    if plan.get("music"):
        m = Path(plan["music"]).expanduser()
        if not m.is_absolute():
            m = job / m
        if not m.exists():
            raise FileNotFoundError(f"Music file not found: {m}")
        shutil.copy2(m, assets / f"music{m.suffix}")
        music = f"assets/music{m.suffix}"

    sfx = plan_sfx(plan, lengths)
    (project / "index.html").write_text(index_html(plan, sfx, music), encoding="utf-8")
    (project / "compositions" / "captions.html").write_text(captions_html(plan), encoding="utf-8")
    return project


def hf(args: List[str], cwd: Path) -> str:
    return run(["node", str(config.HYPERFRAMES_CLI), *args], cwd=cwd).stdout


def check(project: Path) -> Dict:
    out = run(["node", str(config.HYPERFRAMES_CLI), "check", "--json"], cwd=project, allow_fail=True).stdout
    try:
        return json.loads(out[out.index("{"):])
    except ValueError:
        return {"raw": out}


def render(project: Path, out: Path, quality: str = "looks") -> Path:
    hf(["render", ".", "-o", str(out), "-q", quality, "--skill=hyperframes", "--quiet"], project)
    return out
