FROM python:3.11-slim AS base

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    FINANCE_LOCAL_MODE=true

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[app]"

COPY app ./app
COPY data_generation ./data_generation
COPY ingestion ./ingestion
COPY ml ./ml
COPY jobs ./jobs

EXPOSE 8501
CMD ["streamlit", "run", "app/app.py", "--server.port=8501", "--server.address=0.0.0.0"]

# Imagem de testes: dependências de dev e a pasta tests/ só aqui, fora da imagem do App.
FROM base AS test
RUN pip install --no-cache-dir ".[app,dev]"
COPY tests ./tests
CMD ["pytest", "-m", "unit or e2e"]
