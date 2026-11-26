# AutoTTVideo

Платформа для автоматической нарезки интересных и смешных моментов из фильмов, мультфильмов, сериалов и стримов с **анимированным верхним рекламным VPN-баннером**, караоке-субтитрами и автопубликацией в **TikTok** и **YouTube Shorts**.

Архитектура вдохновлена локальным пайплайном [vanwild11/viralcut](https://github.com/vanwild11/viralcut), переработанным в модульный веб-сервис с поддержкой Docker Compose, фонового воркера и лёгким переходом в десктоп-приложение.

## Ключевые возможности

- **Приём видеофайлов и ссылок**: загрузка MP4/MOV/MKV/WebM с диска или скачивание по ссылке (YouTube, Twitch, Kick, прямые ссылки через `yt-dlp`).
- **Гибридный AI-поиск моментов**:
  - распознавание речи с пословными таймкодами (`faster-whisper`, RU/EN/Авто);
  - анализ аудио-пиков (RMS-энергия) и смены сцен (OpenCV);
  - подключаемый OpenAI-совместимый LLM-провайдер (**OpenAI / OpenRouter / Gemini / локальный Ollama**) с автоматическим локальным эвристическим fallback.
- **Анимированный верхний VPN-баннер** (всегда крепится в безопасной верхней зоне, а не поверх центра кадра):
  - **Встроенный конструктор**: название VPN, слоган, промокод, CTA-кнопка, цвета, логотип, эффекты анимации (`shimmer`, `pulse`, `glow`, `marquee`, `bounce`) -> рендер в зацикленный прозрачный `WebM` (VP9 `yuva420p`);
  - **Загрузка готового баннера**: `MP4`, `WebM` с альфа-каналом, `GIF`, `PNG`, `WebP`.
- **Режимы кадрирования 9:16 (1080×1920)**:
  - `cinema_blur` / `cinema_dark` — для фильмов, сериалов и мультфильмов (16:9 кадр по центру без обрезки на размытом или тёмном фоне, баннер сверху, субтитры под видео);
  - `smart_crop` — для стримов и подкастов (динамический 9:16 кроп с трекингом объекта, баннер сверху в safe-zone).
- **Караоке-субтитры и редактор клипов**: генерация ASS с подсветкой активного слова (`viral_yellow`, `neon_cyan`, `clean_white`, `bold_vpn`), редактирование таймкодов и реплик в веб-интерфейсе с быстрым перерендером.
- **Связывание аккаунтов и автопостинг**:
  - **YouTube Data API v3** (OAuth2 + refresh + resumable upload `#Shorts`);
  - **TikTok Content Posting API v2** (OAuth2 с PKCE + chunked upload, режимы `INBOX_DRAFT` и `DIRECT_POST`);
  - очередь публикаций, пакетное планирование каждые *N* часов и автопилот сразу после рендера.

---

## Быстрый запуск через Docker Compose

1. Скопируйте файл переменных окружения:
   ```bash
   cp .env.example .env
   ```
   Задайте надёжный `APP_SECRET_KEY` в `.env`.

2. Запустите стек (`redis`, `api`, `worker`, `frontend`):
   ```bash
   docker compose up --build -d
   ```
   - Веб-интерфейс: http://localhost:3000
   - API и Swagger docs: http://localhost:8000/docs

### Вариант с NVIDIA GPU (ускорение Whisper)
```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build -d
```

### Вариант с PostgreSQL (вместо SQLite по умолчанию)
```bash
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up --build -d
```

---

## Переход «Веб ↔ Десктоп»

Весь UI общается с бэкендом строго через REST/SSE (`/api/v1`), а очередь задач и БД автоматически переключаются через переменные окружения (`REDIS_URL=""`, `DATABASE_URL=sqlite:///...`).

Для запуска как локального десктоп-приложения:
1. Соберите фронтенд:
   ```bash
   cd frontend && npm install && npm run build
   ```
2. (Опционально) установите `pywebview`:
   ```bash
   pip install -r desktop/requirements-desktop.txt
   ```
3. Запустите лаунчер:
   ```bash
   python desktop/launcher.py
   ```
   Если `pywebview` не установлен, интерфейс автоматически откроется в системном браузере, работая локально с in-process воркером и SQLite.

---

## Настройка OAuth для YouTube и TikTok

### YouTube Data API v3
1. В [Google Cloud Console](https://console.cloud.google.com/) создайте проект и включите **YouTube Data API v3**.
2. В **APIs & Services -> Credentials** создайте **OAuth 2.0 Client ID** (Web application).
3. Добавьте Redirect URI: `http://localhost:8000/api/v1/social/youtube/callback` (или ваш домен).
4. Укажите `YOUTUBE_CLIENT_ID` и `YOUTUBE_CLIENT_SECRET` в `.env` или в разделе **Настройки** в интерфейсе.

### TikTok Content Posting API v2
1. В [TikTok for Developers](https://developers.tiktok.com/) создайте приложение и подключите **Login Kit** и **Content Posting API** (scopes: `user.info.basic`, `video.upload`, `video.publish`).
2. Добавьте Redirect URI: `http://localhost:8000/api/v1/social/tiktok/callback`.
3. Укажите `TIKTOK_CLIENT_KEY` и `TIKTOK_CLIENT_SECRET` в `.env` или в разделе **Настройки**.
4. Пока приложение не прошло аудит TikTok, используйте режим аккаунта **Черновик (Inbox)** (`INBOX_DRAFT`). После одобрения переключите на **Прямой пост (`DIRECT_POST`)**.

---

## Тестирование и разработка

### Backend (pytest + ruff)
```bash
backend/.venv/Scripts/python.exe -m pytest backend/tests -v
backend/.venv/Scripts/python.exe -m ruff check backend/app backend/tests
```

### Frontend (Vitest + TypeScript + Vite)
```bash
cd frontend
npm test
npm run build
```
