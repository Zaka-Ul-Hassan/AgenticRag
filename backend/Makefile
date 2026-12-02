run:
	uvicorn app.main:app --reload --app-dir src

worker:
	celery -A app.infrastructure.queue.celery_app worker --loglevel=info

test:
	pytest

migrate:
	alembic upgrade head

up:
	docker compose up -d
