#!/bin/sh
# Запуск сайта в контейнере: обновить базу, при первом запуске загрузить курс, поднять веб-сервер.
set -e

python manage.py migrate --noinput

# Курс загружается из файла только в пустую базу. Дальше содержание меняют на сайте,
# и повторный запуск его не трогает. Файл ключей кладут на том с данными: /app/data/keys.json
python manage.py import_course content/course.json --keys "${KEYS_FILE:-/app/data/keys.json}" --if-empty

exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${WEB_CONCURRENCY:-3}" \
    --access-logfile - \
    --forwarded-allow-ips "*"
