FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations
RUN pip install --no-cache-dir -r requirements.txt \
    && python -c "import psycopg; from sqlalchemy import create_engine; engine = create_engine('postgresql+psycopg://user:pass@localhost/db'); assert engine.dialect.driver == 'psycopg'; print(f'Psycopg {psycopg.__version__}; SQLAlchemy driver {engine.dialect.driver}')"
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
