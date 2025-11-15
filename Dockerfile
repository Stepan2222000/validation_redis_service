# Что: Dockerfile для упаковки сервиса валидации
# Зачем: единообразный запуск без локальных зависимостей

FROM python:3.11-slim

# Что: настройки Python окружения
# Зачем: предсказуемые логи и отсутствие .pyc
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Что: рабочая директория
# Зачем: единая точка запуска в контейнере
WORKDIR /app

# Что: обновляем сертификаты и инструменты сборки pip
# Зачем: устранить TLS/SSL ошибки и ускорить установку пакетов
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --upgrade pip setuptools wheel

# Что: установка зависимостей
# Зачем: подготовить рантайм
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Что: копируем код приложения
# Зачем: собрать образ с исполняемым кодом
COPY app /app

# Что: команда запуска
# Зачем: старт обработчика Redis Stream
CMD ["python", "-u", "runner.py"]
