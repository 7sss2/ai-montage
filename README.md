# ai-montage — ИИ-монтажёр говорящей головы

Сырое вертикальное видео → готовый рилс: паузы вырезаны, динамичные субтитры
(тонкий шрифт + красный рукописный акцент или жирное слово с красной точкой),
ценник «карточкой», панчи (наезды), звуковые эффекты, музыка по желанию.

Всё работает локально: whisper.cpp (речь), ffmpeg (склейка), HyperFrames (графика и рендер).

## Запуск

```bash
python3 -m montage run ~/Downloads/raw.mp4 --name reel1
python3 -m montage run raw.mp4 --name reel1 --music ~/Music/track.mp3
```

Результат: `jobs/reel1/reel1.mp4`.

Шаги: расшифровка → поиск пауз → склейка без пауз → план `edit.json` → проект HyperFrames → рендер.

## Правки

Открой `jobs/<имя>/edit.json` и меняй:

- `groups[].kind` — `script` (рукописный акцент), `bold` (жирное + точка, с наездом), `price` (карточка), `plain`;
- `groups[].accent.text` — текст выделенного слова (исправить опечатку whisper);
- `style` — цвета (`bg`, `ink`, `accent`), высота субтитров `caption_top` (ставь над головой или под лицом, в полосе 288–1248 px), высота ценника `price_top`, ореол текста `halo`, громкость музыки;
- `music` — путь к треку.

Затем пересобери без повторной расшифровки:

```bash
python3 -m montage build jobs/reel1
python3 -m montage build jobs/reel1 --no-render   # только проект, для превью
```

Превью и ручная правка в браузере: `cd jobs/reel1/project && npm run dev`.

## Флаги

| Флаг | Что делает |
|---|---|
| `--lang en` | язык речи (по умолчанию `ru`) |
| `--no-cut` | не вырезать паузы |
| `--music file` | фоновый трек |
| `--quality draft\|looks\|delivery` | качество рендера (по умолчанию `looks`) |
| `--no-render` | собрать проект без рендера |

Пути к whisper-модели, CLI HyperFrames и библиотеке звуков — в `montage/config.py`
(можно переопределить переменными `MONTAGE_WHISPER_MODEL`, `MONTAGE_HYPERFRAMES_CLI`, `MONTAGE_SFX_DIR`).

## Требования

- Python 3.9+, ffmpeg 7+, Node.js
- `whisper-cli` и модель `~/.cache/whisper.cpp/ggml-large-v3-turbo.bin`
- плагин HyperFrames для Claude Code (CLI и звуки берутся из него)

## Тесты

```bash
python3 -m unittest discover -s tests -t .
```

Шрифт Marck Script — SIL Open Font License (`template/fonts/OFL-MarckScript.txt`).
Звуковые эффекты — из библиотеки HyperFrames (см. её `CREDITS.md`).
