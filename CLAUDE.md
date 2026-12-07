# ai-montage

ИИ-монтажёр вертикальных видео с говорящей головой. Пользователь пишет по-русски.

## Когда просят «смонтируй видео X»

1. `python3 -m montage run <путь> --name <имя> --no-render`
2. Прочитай `jobs/<имя>/edit.json` и отредактируй как монтажёр:
   - исправь ошибки распознавания в `text`;
   - выбери, какое слово в группе главное (`accent`), и тип группы
     (`script` / `bold` / `price` / `plain`) — не больше одного `bold` подряд,
     `price` только для цен и больших чисел;
   - если лицо в кадре выше/ниже обычного — поправь `style.caption_top`
     (субтитры должны быть над головой, в полосе 288–1248 px).
3. `python3 -m montage build jobs/<имя>` — рендер в `jobs/<имя>/<имя>.mp4`.
4. Проверь результат: контакт-лист `ffmpeg -i out.mp4 -vf "fps=2,scale=200:-1,tile=9x5" -frames:v 1 grid.jpg`.

## Устройство

- `montage/transcribe.py` — whisper.cpp → фразы; слова тайминг получают по длине внутри фразы.
- `montage/cuts.py` — silencedetect → куски речи → склейка ffmpeg, перенос таймингов.
- `montage/plan.py` — слова → группы субтитров → `edit.json`.
- `montage/build.py` — `edit.json` → проект HyperFrames (`index.html` + `compositions/captions.html`) → рендер.
- CLI HyperFrames вызывается через `node <plugin>/scripts/plugin-cli.mjs` (путь в `config.py`), не через `npx` напрямую.

Тесты: `python3 -m unittest discover -s tests -t .`
