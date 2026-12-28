FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir --default-timeout=120 --retries 10 -r requirements.txt

RUN pip install --no-cache-dir --default-timeout=300 --retries 5 openpyxl==3.1.5

COPY . .

RUN useradd --create-home app

USER app

EXPOSE 8006

CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:8006 --workers 3 --timeout 60"]