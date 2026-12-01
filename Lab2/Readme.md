# PDF Template Service (Python 3.15 + FastAPI + xhtml2pdf + Quill.js)

Минималистичный веб-сервис для создания HTML-шаблонов в WYSIWYG-редакторе, подстановки параметров через Python **t-strings** и генерации PDF-документов.

## Требования

- **Python 3.15** (строго `3.15.*`)
- Пакетный менеджер **uv** (`https://docs.astral.sh/uv/`)
- Для кириллицы в PDF: системный шрифт `DejaVuSans.ttf` / `Arial.ttf` (или положите `DejaVuSans.ttf` в корень проекта)

## Установка и запуск

```bash
# 1. Зафиксировать Python 3.15 и установить зависимости
uv python pin 3.15
uv sync

# 2. Запустить сервер (режим разработки)
uv run fastapi dev pdf_server.py

# или в production-режиме:
uv run fastapi run pdf_server.py