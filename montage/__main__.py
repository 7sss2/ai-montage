"""CLI: python3 -m montage run <video> | build <job>"""
import argparse
import json
import logging
import shutil
import sys
from pathlib import Path

from . import build, config, cuts, plan, transcribe

log = logging.getLogger("montage")


def cmd_run(args: argparse.Namespace) -> Path:
    src = Path(args.video).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video not found: {src}")
    job = config.JOBS_DIR / (args.name or src.stem)
    work = job / "work"
    work.mkdir(parents=True, exist_ok=True)

    log.info("1/5 Расшифровка речи (whisper)…")
    phrases = transcribe.transcribe(src, work, args.lang)
    duration = cuts.probe_duration(src)

    if args.no_cut:
        segments = [(0.0, duration)]
    else:
        log.info("2/5 Поиск пауз…")
        segments = cuts.keep_segments(duration, cuts.detect_silences(src, duration))
    removed = duration - sum(e - s for s, e in segments)
    log.info("    оставлено %d кусков, вырезано %.1f с пауз", len(segments), removed)

    log.info("3/5 Склейка без пауз…")
    cuts.cut_video(src, segments, work / "cut.mp4")
    cut_duration = cuts.probe_duration(work / "cut.mp4")
    words = transcribe.split_into_words(cuts.remap_segments(phrases, segments))
    (work / "words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")

    log.info("4/5 План монтажа (edit.json)…")
    edit = plan.build_plan(words, cut_duration, "cut.mp4")
    if args.music:
        edit = {**edit, "music": str(Path(args.music).expanduser().resolve())}
    (job / "edit.json").write_text(json.dumps(edit, ensure_ascii=False, indent=2), encoding="utf-8")
    return finish(job, edit, args)


def cmd_build(args: argparse.Namespace) -> Path:
    job = Path(args.job).expanduser().resolve()
    edit = json.loads((job / "edit.json").read_text(encoding="utf-8"))
    return finish(job, edit, args)


def finish(job: Path, edit: dict, args: argparse.Namespace) -> Path:
    log.info("5/5 Сборка проекта HyperFrames…")
    project = build.write_project(edit, job)
    report = build.check(project)
    errors = report.get("errors") or []
    if errors:
        log.warning("check нашёл ошибки: %s", json.dumps(errors, ensure_ascii=False)[:1500])
    if args.no_render:
        log.info("Проект: %s (рендер пропущен)", project)
        return project
    out = job / f"{job.name}.mp4"
    log.info("Рендер… (обычно 1–3 мин на ролик до минуты)")
    build.render(project, out, args.quality)
    log.info("Готово: %s", out)
    return out


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(prog="montage", description="ИИ-монтажёр говорящей головы")
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("run", help="сырое видео → готовый рилс")
    pr.add_argument("video")
    pr.add_argument("--name", help="имя задачи (папка в jobs/)")
    pr.add_argument("--lang", default="ru")
    pr.add_argument("--music", help="фоновый трек (mp3/wav)")
    pr.add_argument("--no-cut", action="store_true", help="не вырезать паузы")

    pb = sub.add_parser("build", help="пересобрать из отредактированного edit.json")
    pb.add_argument("job", help="папка задачи, например jobs/test")

    for sp in (pr, pb):
        sp.add_argument("--no-render", action="store_true", help="только собрать проект")
        sp.add_argument("--quality", default="looks", choices=["draft", "looks", "delivery"])

    args = p.parse_args()
    for tool in ("ffmpeg", "ffprobe", "node"):
        if not shutil.which(tool):
            log.error("Не найден %s", tool)
            return 1
    try:
        (cmd_run if args.cmd == "run" else cmd_build)(args)
    except (RuntimeError, FileNotFoundError) as exc:
        log.error("Ошибка: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
