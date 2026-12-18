FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_HOST=0.0.0.0 \
    APP_PORT=8000 \
    LOG_LEVEL=INFO \
    ENVIRONMENT=production \
    DATA_DIR=data \
    ACTIONS_LOG_PATH=actions_log.jsonl

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY data ./data
COPY alcovia_tools ./alcovia_tools

EXPOSE 8000

CMD ["uvicorn", "alcovia_tools.app:app", "--host", "0.0.0.0", "--port", "8000"]
