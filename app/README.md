# BizChat AI

FastAPI backend for an ecommerce FAQ chatbot that answers grounded customer questions in Bahasa Indonesia.

## Features

- Anonymous website chat sessions
- FAQ retrieval from Google Sheets
- OpenAI moderation, embeddings, and grounded answer generation
- PostgreSQL persistence with `pgvector`
- Email handoff for low-confidence or out-of-scope requests
- Dockerized local stack with Postgres

## Quick start

1. Create a virtual environment and install dependencies.
2. Copy `.env.example` to `.env` and fill the required values.
3. Run `alembic upgrade head`.
4. Start the app with `uvicorn main:app --reload`.

## API

- `POST /api/v1/sessions`
- `POST /api/v1/chat`
- `POST /internal/kb/sync`
- `GET /healthz`

