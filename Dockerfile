FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alerts ./alerts
COPY worker ./worker
COPY schema.sql ./schema.sql

EXPOSE 8000

# One image, two start commands. Night 0 runs the API only.
# The worker's start command is: python -m worker.check_sites
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
