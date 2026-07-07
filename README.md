# YouTube MP3 Telegram Bot

Telegram-бот, который принимает ссылки на YouTube, скачивает аудиодорожку в MP3 и отправляет файл обратно пользователю.

Запускается на **GitHub Actions** раз в час (или вручную). Токен и настройки хранятся в Secrets/Variables репозитория.

## Как это работает

1. При каждом запуске бот запрашивает новые сообщения через `getUpdates`
2. Отфильтровывает сообщения старше 4 часов (поле `date`)
3. Ищет в тексте YouTube-ссылки всех поддерживаемых форматов
4. Получает название видео через `yt-dlp --print title`
5. Очищает название от недопустимых символов, обрезает до 100 символов
6. Скачивает аудио через `yt-dlp` в MP3
7. Отправляет файл пользователю через `sendAudio` с оригинальным названием видео
8. Сохраняет `update_id` в GitHub Actions Cache — при следующем запуске обрабатываются только новые сообщения

## Поддерживаемые форматы ссылок

```
https://www.youtube.com/watch?v=VIDEO_ID
https://www.youtube.com/watch?v=VIDEO_ID?params
https://www.youtube.com/watch?v=VIDEO_ID?params1=111&params2=222
https://youtu.be/VIDEO_ID
https://youtu.be/VIDEO_ID?params
https://youtu.be/VIDEO_ID?params1=111&params2=222
https://www.youtube.com/live/VIDEO_ID
https://www.youtube.com/live/VIDEO_ID?params
https://www.youtube.com/live/v=VIDEO_ID?params1=111&params2=222
```

## Настройка

### Secrets (GitHub Secrets)

| Secret | Описание | Обязательный |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Токен Telegram-бота (от @BotFather) | Да |
| `ALLOWED_TG_USER_IDS` | ID разрешённых пользователей через запятую, например `123,456`. Если не задан — бот доступен всем | Нет |

### Variables (GitHub Variables)

| Variable | По умолчанию | Описание |
|---|---|---|
| `AUDIO_SPEED` | `1` | Качество VBR (0-9, где 0 — лучшее). Используется если `AUDIO_BITRATE` пустой |
| `AUDIO_BITRATE` | `128` | CBR битрейт в kbps. Если задан — используется он, иначе `AUDIO_SPEED` |

### Локальный запуск (.env)

```env
TELEGRAM_BOT_TOKEN=your_bot_token_here
AUDIO_SPEED=1
AUDIO_BITRATE=128
ALLOWED_TG_USER_IDS=123456789,987654321
```

## GitHub Actions

Workflow: `.github/workflows/bot.yml`

- **Триггеры:** `0 * * * *` (каждый час) + `workflow_dispatch` (вручную)
- **Что делает:**
  1. Восстанавливает `last_update_id.txt` из GitHub Actions Cache
  2. Устанавливает ffmpeg и Python-зависимости (yt-dlp, requests)
  3. Запускает `main.py`
  4. Сохраняет обновлённый `last_update_id.txt` обратно в кэш

**Важно:** yt-dlp каждый раз обновляется до последней версии (`pip install -U`).

## Локальная разработка

```bash
pip install -r requirements.txt
sudo apt install ffmpeg    # Linux
brew install ffmpeg        # macOS

cp .env.example .env
# заполнить .env

python main.py
```

## Структура проекта

```
.
├── main.py                       # Основной скрипт
├── requirements.txt              # Зависимости
├── .env.example                  # Пример конфига
├── .gitignore
├── README.md
└── .github/workflows/bot.yml     # GitHub Actions
```

## Ограничения

- Telegram Bot API: файлы не более 50 MB. Если MP3 превышает ~48 MB — файл пропускается
- Обрабатываются только сообщения не старше 4 часов
- Обрабатываются только текстовые сообщения (не команды, не replies)