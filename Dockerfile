FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data

WORKDIR /app

COPY requirements.txt requirements-prod.txt ./
RUN pip install --no-cache-dir -r requirements-prod.txt

COPY . .

# Статика собирается при сборке образа. Ключ здесь временный, настоящий задаётся при запуске.
RUN SECRET_KEY=build-only DEBUG=0 DATA_DIR=/tmp/build-data python manage.py collectstatic --noinput \
    && useradd --create-home --uid 10001 app \
    && mkdir -p /app/data \
    && chown -R app:app /app/data

USER app
EXPOSE 8000
VOLUME ["/app/data"]

ENTRYPOINT ["sh", "/app/entrypoint.sh"]
