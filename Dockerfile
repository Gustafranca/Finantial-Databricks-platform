FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    FINANCE_LOCAL_MODE=true

COPY requirements-dev.txt requirements.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY src ./src
COPY app ./app
COPY data_generation ./data_generation
COPY ingestion ./ingestion
COPY ml ./ml
COPY jobs ./jobs
COPY tests ./tests
COPY pyproject.toml ./

EXPOSE 8501
CMD ["streamlit", "run", "app/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
