# DistribuERP

DistribuERP is a distributor trading management system for purchase, inventory, sales, delivery, accounts receivable/payable, payments and audit operations.

## Technology

- React, Vite, TypeScript and plain CSS
- FastAPI, SQLAlchemy 2, Pydantic and Alembic
- PostgreSQL
- Docker Compose

## Local setup

```bash
docker compose up --build
docker compose exec backend python -m app.seed
```

Open the application at http://localhost:5173 and the API documentation at http://localhost:8000/api/docs.

Demo credentials:

- Email: `owner@distribuerp.test`
- Password: `Owner@123`

## Development

Backend:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[test]"
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

## Database

Migrations are stored in `backend/migrations/`. Apply or create them with:

```bash
cd backend
alembic upgrade head
alembic revision --autogenerate -m "describe change"
```

Copy `.env.example` to `.env` and replace secrets before production use.

## Verification

```bash
cd backend
pytest
```

```bash
cd frontend
npm run build
```
