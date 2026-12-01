FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend ./backend
COPY database ./database
COPY smc_engine ./smc_engine
COPY risk_management ./risk_management
COPY trade_execution ./trade_execution
COPY whatsapp_integration ./whatsapp_integration
COPY learning_engine ./learning_engine

RUN useradd --create-home --shell /bin/bash smcuser && \
    mkdir -p /app/database/backups && \
    chown -R smcuser:smcuser /app

USER smcuser
EXPOSE 8000

CMD ["uvicorn", "backend.fastapi_app:app", "--host", "0.0.0.0", "--port", "8000"]
